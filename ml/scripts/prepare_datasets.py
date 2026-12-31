"""Split and convert the audited datasets for training (checklist phase 04).

    python ml/scripts/prepare_datasets.py split                      freeze the 80/10/10 manifests
    python ml/scripts/prepare_datasets.py convert vehide --archive vehide.zip [--workers 4]
    python ml/scripts/prepare_datasets.py check vehide               verify the converted archive

Run ``audit_datasets.py`` first: its scan cache and report are the input. The original datasets
are only read. The two datasets are never mixed; each has its own split, classes and archive.

Outputs
    ml/configs/splits/<dataset>.csv             image, md5, split, group (versioned, frozen)
    ml/configs/splits/<dataset>_exclusions.csv  images left out, with the reason
    ml/configs/splits/<dataset>_classes.json    class id -> name used by training and inference
    ml/reports/dataset_split/<dataset>.json     counts, class balance and leakage checks
    ml/data/prepared/<dataset>.zip              YOLO segmentation images + labels (git-ignored)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import time
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from audit_datasets import (
    CACHE_DIR,
    LOADERS,
    MIN_PLATE_MATCH,
    REPO,
    REPORT_DIR,
    TINY_AREA_PX,
    VISIT_SECONDS,
    caption_size,
    capture_time,
    dataset_root,
    group_pairs,
    polygon_area,
    readable_plate,
    same_vehicle_pairs,
)
from PIL import Image, ImageChops, ImageDraw

SPLIT_DIR = REPO / "ml" / "configs" / "splits"
SPLIT_REPORT_DIR = REPO / "ml" / "reports" / "dataset_split"
PREPARED_DIR = REPO / "ml" / "data" / "prepared"

SEED = 20261223
SHARES = {"train": 0.8, "val": 0.1, "test": 0.1}

# Plate lines compared over ALL dates (the audit compares photos within 10 minutes only). Set by
# viewing sample pairs per score band. Merging two cars is harmless here, missing one is not, so
# the limits are low. The constant "BKS: " prefix of the large caption is ignored.
ANY_DATE_MATCH = {"large": 0.6, "small": 0.8}
LARGE_PLATE_BITS = int(("0" * 55 + "1" * 285) * 22, 2)

LONG_SIDE = 1024  # converted images are reduced to this; never enlarged
JPEG_QUALITY = 90
COVER_GREY = (114, 114, 114)  # same grey that YOLO training uses for padding


# --------------------------------------------------------------------------- vehicle groups
def match_plates(job: tuple[list[int], float, int, int]) -> list[tuple[int, int]]:
    masks, minimum, start, step = job
    found = []
    for i in range(start, len(masks), step):
        a = masks[i]
        for j in range(i + 1, len(masks)):
            b = masks[j]
            if (a & b).bit_count() >= minimum * ((a | b).bit_count() or 1):
                found.append((i, j))
    return found


def vehicle_pairs(names: list[str], rows: dict[str, dict], workers: int) -> list[tuple[int, int]]:
    pairs = [
        (i, j)
        for i, j, score, size in same_vehicle_pairs(names, rows)
        if score >= MIN_PLATE_MATCH[size]
    ]
    with ProcessPoolExecutor(workers) as pool:
        for size, minimum in ANY_DATE_MATCH.items():
            keep = LARGE_PLATE_BITS if size == "large" else -1
            plates = [
                (i, p[2] & keep)
                for i, n in enumerate(names)
                if (p := readable_plate(n, rows[n])) and p[1] == size
            ]
            jobs = [([m for _, m in plates], minimum, s, workers) for s in range(workers)]
            for part in pool.map(match_plates, jobs):
                pairs += [(plates[a][0], plates[b][0]) for a, b in part]
    return pairs


# --------------------------------------------------------------------------- split
def assign_groups(
    groups: list[list[str]],
    labels: dict[str, set[str]],
    train_only: set[str],
    seed: int,
) -> dict[str, str]:
    """Put whole groups into splits so that image and per-class counts approach SHARES.

    Large groups go first; each group goes where it leaves the smallest relative error.
    """
    want: dict[str, Counter] = {s: Counter() for s in SHARES}
    have: dict[str, Counter] = {s: Counter() for s in SHARES}
    totals: Counter = Counter()
    for g in groups:
        for n in g:
            totals.update(["", *labels[n]])
    for s, share in SHARES.items():
        for key, count in totals.items():
            want[s][key] = share * count
        want[s][""] = round(want[s][""])

    order = sorted(groups)
    random.Random(seed).shuffle(order)  # noqa: S311 - repeatable split, not security
    order.sort(key=lambda g: (not train_only.intersection(g), -len(g)))
    result = {}
    for g in order:
        add: Counter = Counter()
        for n in g:
            add.update(["", *labels[n]])
        if train_only.intersection(g):
            best = "train"
        else:

            def need(s: str, add: Counter = add) -> tuple[bool, float]:
                room = have[s][""] + add[""] <= want[s][""]
                gain = sum(c * (want[s][k] - have[s][k]) / want[s][k] for k, c in add.items())
                return room, gain

            best = max(SHARES, key=need)
        have[best].update(add)
        result.update(dict.fromkeys(g, best))
    return result


def clean_objects(image: dict) -> list[dict]:
    """Drop polygons that enclose no usable area; everything else is kept as labelled."""
    kept = []
    for o in image["objects"]:
        polygons = [p for p in o["polygons"] if len(p) >= 3 and polygon_area(p) > TINY_AREA_PX]
        if polygons:
            kept.append({"label": o["label"], "polygons": polygons})
    return kept


def seconds_to_nearest(when: float, sorted_times: list[float]) -> float:
    k = bisect_left(sorted_times, when)
    return min((abs(when - t) for t in sorted_times[max(0, k - 1) : k + 1]), default=float("inf"))


def make_split(name: str, workers: int) -> dict:
    images = LOADERS[name](dataset_root(name))
    text = (CACHE_DIR / f"{name}_scan.jsonl").read_text(encoding="utf-8")
    rows = {r["name"]: r for r in map(json.loads, text.splitlines())}
    audit = json.loads((REPORT_DIR / f"{name}.json").read_text(encoding="utf-8"))
    if missing := images.keys() - rows.keys():
        raise SystemExit(f"{len(missing)} images are not in the audit cache; run the audit again")

    excluded = dict.fromkeys(audit["unreadable"], "unreadable")
    excluded |= dict.fromkeys(audit["incomplete_jpeg"], "picture data missing (grey area)")
    objects = {n: clean_objects(i) for n, i in images.items()}
    for n, kept in objects.items():
        if not kept:
            excluded.setdefault(n, "no usable annotation")
    for group in audit["exact_duplicate_groups"]:
        excluded |= dict.fromkeys(sorted(group)[1:], "exact duplicate")

    # Excluded photos still take part in the grouping: one may be the only link between two
    # photos of the same vehicle.
    every = sorted(images.keys() - audit["unreadable"].keys())
    names = [n for n in every if n not in excluded]
    index = {n: k for k, n in enumerate(every)}
    near = [
        (index[p["a"]], index[p["b"]])
        for p in audit["near_duplicate_pairs"]
        if p["a"] in index and p["b"] in index
    ]
    pairs, unknown = list(near), set()
    if name == "vehide":
        pairs += vehicle_pairs(every, rows, workers)
        unknown = {n for n in names if not readable_plate(n, rows[n])}
    groups = [[every[k] for k in g if every[k] not in excluded] for g in group_pairs(pairs)]
    groups = [g for g in groups if g]
    grouped = {n for g in groups for n in g}
    groups += [[n] for n in names if n not in grouped]

    labels = {n: {o["label"] for o in objects[n]} for n in names}
    split = assign_groups(groups, labels, unknown, SEED)

    # A photo without a plate line may still show a car of the val/test part. When it was taken
    # within one visit of such a photo it is left out instead of trusted.
    times = {n: t.timestamp() for n in names if (t := capture_time(n))}
    held_out = sorted(times[n] for n in names if n in times and split[n] != "train")
    for n in sorted(unknown & times.keys()):
        if split[n] == "train" and seconds_to_nearest(times[n], held_out) <= VISIT_SECONDS:
            excluded[n] = "vehicle unknown, taken within 10 min of a val/test photo"
            del split[n]

    group_id = {n: k for k, g in enumerate(sorted(groups)) for n in g}
    SPLIT_DIR.mkdir(parents=True, exist_ok=True)
    SPLIT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(
        SPLIT_DIR / f"{name}.csv",
        ["image", "md5", "split", "group"],
        [[n, rows[n]["md5"], split[n], group_id[n]] for n in sorted(split)],
    )
    write_csv(
        SPLIT_DIR / f"{name}_exclusions.csv",
        ["image", "reason"],
        [[n, excluded[n]] for n in sorted(excluded)],
    )
    classes = sorted({o["label"] for i in images.values() for o in i["objects"]})
    (SPLIT_DIR / f"{name}_classes.json").write_text(
        json.dumps(dict(enumerate(classes)), indent=1) + "\n", encoding="utf-8", newline="\n"
    )

    report: dict = {
        "dataset": name,
        "seed": SEED,
        "images_in_dataset": len(images),
        "images_used": len(split),
        "images": dict(Counter(split.values())),
        "excluded": dict(Counter(excluded.values())),
        "polygons_dropped_as_tiny": sum(
            len(o["polygons"]) for i in images.values() for o in i["objects"]
        ) - sum(len(o["polygons"]) for kept in objects.values() for o in kept),
        "groups": len(groups),
        "largest_group": max(map(len, groups)),
        "unknown_vehicle_photos_in_train": sum(n in split for n in unknown),
    }  # fmt: skip
    report["classes"] = {
        c: {
            "images": dict(Counter(split[n] for n in split if c in labels[n])),
            "objects": dict(
                Counter(split[n] for n in split for o in objects[n] if o["label"] == c)
            ),
        }
        for c in classes
    }
    report["leakage"] = leakage(split, {n: rows[n]["md5"] for n in split}, group_id, near, every)
    if name == "vehide":
        # independent of the grouping code: the audit's own vehicle groups
        audit_groups = [{split[n] for n in g if n in split} for g in audit["same_vehicle_groups"]]
        report["leakage"]["audit_vehicles_in_several_splits"] = sum(
            len(s) > 1 for s in audit_groups
        )
    path = SPLIT_REPORT_DIR / f"{name}.json"
    path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    return report


def leakage(
    split: dict[str, str],
    md5: dict[str, str],
    group: dict[str, int],
    near: list[tuple[int, int]],
    names: list[str],
) -> dict[str, int]:
    def crossing(key: dict) -> int:
        seen = defaultdict(set)
        for n, s in split.items():
            seen[key[n]].add(s)
        return sum(len(s) > 1 for s in seen.values())

    return {
        "groups_in_several_splits": crossing(group),
        "identical_files_in_several_splits": crossing(md5),
        "near_duplicates_in_several_splits": sum(
            split.get(names[a], "") != split.get(names[b], "")
            for a, b in near
            if names[a] in split and names[b] in split
        ),
    }


def write_csv(path: Path, header: list[str], lines: list[list]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(lines)


def read_manifest(name: str) -> list[dict[str, str]]:
    with (SPLIT_DIR / f"{name}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# --------------------------------------------------------------------------- conversion
def join_polygons(polygons: list[list]) -> list:
    """One outline for an object made of separate pieces (YOLO labels allow a single polygon).

    Pieces are linked by a line of zero width between their closest points.
    """
    ring = list(polygons[0])
    for piece in polygons[1:]:
        _, i, j = min(
            ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2, i, j)
            for i, a in enumerate(ring)
            for j, b in enumerate(piece)
        )
        ring = ring[: i + 1] + piece[j:] + piece[: j + 1] + ring[i:]
    return ring


def label_line(class_id: int, polygons: list[list], width: int, height: int) -> str:
    points = (
        f"{min(max(x / width, 0), 1):.6f} {min(max(y / height, 0), 1):.6f}"
        for x, y in join_polygons(polygons)
    )
    return f"{class_id} {' '.join(points)}"


def caption_box(name: str, width: int, height: int) -> tuple[int, int, int, int]:
    """Area of the burned-in caption (time, plate, staff name or phone number)."""
    if capture_time(name):
        return (0, 0, 380, 96) if caption_size(width, height) == "large" else (0, 0, 230, 48)
    return (0, 0, 280, 96)


def safe_stem(name: str) -> str:
    folder, file = name.split("/")[0], Path(name).stem
    prefix = f"{folder.removesuffix('_images')}_" if folder.endswith("_images") else ""
    return prefix + re.sub(r"[^A-Za-z0-9-]+", "_", file).strip("_")


def convert_image(data: bytes, name: str, cover: bool) -> tuple[bytes, int, int]:
    with Image.open(io.BytesIO(data)) as im:
        width, height = im.size
        rgb = im.convert("RGB")
    if cover:
        rgb.paste(COVER_GREY, caption_box(name, width, height))
    scale = min(1.0, LONG_SIDE / max(width, height))
    if scale < 1:
        size = (round(width * scale), round(height * scale))
        rgb = rgb.resize(size, Image.Resampling.LANCZOS)
    out = io.BytesIO()
    rgb.save(out, "JPEG", quality=JPEG_QUALITY)
    return out.getvalue(), width, height


def convert_chunk(job: tuple[str, str | None, list[str], bool]) -> list[tuple[str, bytes]]:
    root, archive, names, cover = job
    done = []
    zf = zipfile.ZipFile(archive) if archive else None
    for n in names:
        data = zf.read(n) if zf else (Path(root) / n).read_bytes()
        done.append((n, convert_image(data, n, cover)[0]))
    if zf:
        zf.close()
    return done


def data_yaml(classes: dict[str, str]) -> str:
    names = "".join(f"  {k}: {v}\n" for k, v in classes.items())
    return f"train: images/train\nval: images/val\ntest: images/test\nnames:\n{names}"


def add_file(zf: zipfile.ZipFile, path: str, data: bytes | str) -> None:
    zf.writestr(zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), data)  # fixed date: repeatable zip


def convert(name: str, archive: str | None, workers: int) -> Path:
    root = dataset_root(name)
    images = LOADERS[name](root)
    split = {r["image"]: r["split"] for r in read_manifest(name)}
    classes = json.loads((SPLIT_DIR / f"{name}_classes.json").read_text(encoding="utf-8"))
    ids = {v: int(k) for k, v in classes.items()}
    names = sorted(split)
    stems = {n: safe_stem(n) for n in names}
    if len(set(stems.values())) != len(stems):
        raise SystemExit("two images would get the same converted name")

    PREPARED_DIR.mkdir(parents=True, exist_ok=True)
    target = PREPARED_DIR / f"{name}.zip"
    partial = target.with_suffix(".partial")
    jobs = [
        (str(root), archive, names[i : i + 40], name == "vehide") for i in range(0, len(names), 40)
    ]
    with zipfile.ZipFile(partial, "w") as zf, ProcessPoolExecutor(workers) as pool:
        add_file(zf, "data.yaml", data_yaml(classes))
        for chunk in pool.map(convert_chunk, jobs):
            for n, data in chunk:
                im = images[n]
                lines = [
                    label_line(ids[o["label"]], o["polygons"], im["width"], im["height"])
                    for o in clean_objects(im)
                ]
                add_file(zf, f"images/{split[n]}/{stems[n]}.jpg", data)
                add_file(zf, f"labels/{split[n]}/{stems[n]}.txt", "\n".join(lines) + "\n")
    partial.replace(target)
    return target


# --------------------------------------------------------------------------- verification
def raster(polygons: list[list], size: tuple[int, int]) -> Image.Image:
    mask = Image.new("1", size)
    draw = ImageDraw.Draw(mask)
    for p in polygons:
        draw.polygon([(round(x), round(y)) for x, y in p], fill=1)  # Pillow truncates
    return mask


def pixel_count(mask: Image.Image) -> int:
    return sum(mask.histogram()[1:])


def mask_iou(a: Image.Image, b: Image.Image) -> float:
    both = pixel_count(ImageChops.logical_and(a, b))
    either = pixel_count(ImageChops.logical_or(a, b))
    return both / either if either else 1.0


def parse_label(line: str) -> tuple[int, list[tuple[float, float]]]:
    cls, *numbers = line.split()
    xy = [float(v) for v in numbers]
    return int(cls), list(zip(xy[::2], xy[1::2], strict=True))


def check(name: str, sample: int) -> dict:
    """Compare the converted archive with the manifest and the original annotations."""
    images = LOADERS[name](dataset_root(name))
    manifest = read_manifest(name)
    classes = json.loads((SPLIT_DIR / f"{name}_classes.json").read_text(encoding="utf-8"))
    rng = random.Random(SEED)  # noqa: S311
    problems: list[str] = []
    ious: dict[str, float] = {}
    objects = Counter()
    with zipfile.ZipFile(PREPARED_DIR / f"{name}.zip") as zf:
        inside = set(zf.namelist())
        expected = {"data.yaml"}
        for r in manifest:
            stem = safe_stem(r["image"])
            expected |= {f"images/{r['split']}/{stem}.jpg", f"labels/{r['split']}/{stem}.txt"}
        problems += [f"missing or unexpected file: {f}" for f in sorted(inside ^ expected)[:20]]
        for r in manifest:
            path = f"labels/{r['split']}/{safe_stem(r['image'])}.txt"
            if path not in inside:
                continue
            lines = zf.read(path).decode().splitlines()
            source = clean_objects(images[r["image"]])
            if len(lines) != len(source):
                problems.append(f"{path}: {len(lines)} labels, expected {len(source)}")
            for line, o in zip(lines, source, strict=False):
                cls, points = parse_label(line)
                objects[r["split"]] += 1
                if classes.get(str(cls)) != o["label"]:
                    problems.append(f"{path}: wrong class")
                if len(points) < 3 or any(not (0 <= v <= 1) for q in points for v in q):
                    problems.append(f"{path}: invalid polygon")
        several = [
            r
            for r in manifest
            if any(len(o["polygons"]) > 1 for o in images[r["image"]]["objects"])
        ]
        picked = rng.sample(manifest, min(sample, len(manifest)))
        picked += rng.sample(several, min(sample // 2, len(several)))
        for r in picked:
            stem = safe_stem(r["image"])
            im = images[r["image"]]
            with Image.open(io.BytesIO(zf.read(f"images/{r['split']}/{stem}.jpg"))) as pic:
                size = pic.size
                pic.load()
            if max(size) > LONG_SIDE or abs(size[0] / size[1] - im["width"] / im["height"]) > 0.01:
                problems.append(f"{stem}: unexpected size {size}")
            lines = zf.read(f"labels/{r['split']}/{stem}.txt").decode().splitlines()
            for k, (line, o) in enumerate(zip(lines, clean_objects(im), strict=False)):
                sx, sy = size[0] / im["width"], size[1] / im["height"]
                truth = raster([[(x * sx, y * sy) for x, y in p] for p in o["polygons"]], size)
                points = parse_label(line)[1]
                made = raster([[(x * size[0], y * size[1]) for x, y in points]], size)
                if pixel_count(truth) >= 400:  # below 20 x 20 px one pixel changes the score
                    ious[f"{stem}#{k}"] = mask_iou(truth, made)
    worst = sorted(ious.items(), key=lambda kv: kv[1])[:10]
    result = {
        "dataset": name,
        "images": len(manifest),
        "objects": dict(objects),
        "problems": problems[:50],
        "problem_count": len(problems),
        "masks_compared": len(ious),
        "mean_mask_iou": round(sum(ious.values()) / len(ious), 5),
        "lowest_mask_iou": worst,
    }
    path = SPLIT_REPORT_DIR / f"{name}_conversion_check.json"
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    return result


def montage(name: str, per_split: int = 8) -> None:
    """Converted images with their labels drawn, for review by eye (git-ignored)."""
    classes = json.loads((SPLIT_DIR / f"{name}_classes.json").read_text(encoding="utf-8"))
    palette = ["red", "lime", "cyan", "yellow", "magenta", "orange", "deepskyblue", "white"]
    rng = random.Random(SEED)  # noqa: S311
    rows = read_manifest(name)
    cell = 400
    sheet = Image.new("RGB", (cell * 6, cell * -(-per_split * 3 // 6)), "white")
    k = 0
    with zipfile.ZipFile(PREPARED_DIR / f"{name}.zip") as zf:
        for split in SHARES:
            for r in rng.sample([r for r in rows if r["split"] == split], per_split):
                stem = safe_stem(r["image"])
                with Image.open(io.BytesIO(zf.read(f"images/{split}/{stem}.jpg"))) as im:
                    im.thumbnail((cell - 4, cell - 4))
                    pic = im.convert("RGB")
                draw = ImageDraw.Draw(pic)
                for line in zf.read(f"labels/{split}/{stem}.txt").decode().splitlines():
                    cls, points = parse_label(line)
                    pts = [(x * pic.width, y * pic.height) for x, y in points]
                    colour = palette[cls % len(palette)]
                    draw.line([*pts, pts[0]], fill=colour, width=2)
                    draw.text(pts[0], classes[str(cls)], fill=colour, stroke_width=1,
                              stroke_fill="black")  # fmt: skip
                draw.text((4, pic.height - 14), split, fill="white", stroke_width=2,
                          stroke_fill="black")  # fmt: skip
                sheet.paste(pic, (k % 6 * cell, k // 6 * cell))
                k += 1
    sheet.save(CACHE_DIR / f"{name}_converted.jpg", quality=88)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["split", "convert", "check"])
    parser.add_argument("dataset", nargs="?", choices=LOADERS, help="default: both")
    parser.add_argument("--archive", help="original zip to read image bytes from (faster)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sample", type=int, default=300, help="images compared mask by mask")
    args = parser.parse_args()
    for name in [args.dataset] if args.dataset else list(LOADERS):
        start = time.time()
        if args.step == "split":
            r = make_split(name, args.workers)
            print(json.dumps(r, indent=1))
        elif args.step == "convert":
            path = convert(name, args.archive, args.workers)
            print(f"{path} {path.stat().st_size / 1e6:.0f} MB")
        else:
            r = check(name, args.sample)
            montage(name)
            print(json.dumps(r, indent=1))
        print(f"{name}: {args.step} took {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
