"""Read-only audit of the Car Parts and VehiDE datasets (roadmap Phase 5).

    python ml/scripts/audit_datasets.py car_parts [--archive car-parts.zip] [--workers 2]
    python ml/scripts/audit_datasets.py vehide    [--archive vehide.zip]    [--workers 3]

Dataset folders come from AUTOINSPECT_CAR_PARTS_DATASET_DIR / AUTOINSPECT_VEHIDE_DATASET_DIR
(environment or backend/.env). The dataset folders are never modified. ``--archive`` reads the
image bytes from the original zip (sequential, CRC-checked, much faster on Windows) after
checking that every file on disk has the same size as its zip entry.

Outputs
    ml/reports/dataset_audit/<dataset>.json and .md   results (no images)
    ml/data/audit/                                    scan cache and overlays (git-ignored:
                                                      photos may show plates or names)
Requires Pillow only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import re
import statistics
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
REPORT_DIR = REPO / "ml" / "reports" / "dataset_audit"
CACHE_DIR = REPO / "ml" / "data" / "audit"

HASH_SIDE = 16  # difference hash of 16 x 16 = 256 bits
MAX_HASH_DISTANCE = 32  # candidate near-duplicate: at most this many different bits ...
MAX_THUMB_DIFF = 12.0  # ... and mean absolute grey difference (0-255) of 32 x 32 thumbnails
TINY_AREA_PX = 16.0

# VehiDE photos carry a yellow caption whose second line is the number plate. Photos with a short
# side of 600 (or 388) px carry the small caption, all others the large one (measured per size).
# Two photos taken within VISIT_SECONDS whose plate lines match show one vehicle.
# The minimum match was set by viewing sample pairs from every score band.
SMALL_CAPTION_SIDES = (388, 600)
PLATE_BOX = {"large": (0, 36, 340, 58), "small": (31, 16, 131, 30)}
PLATE_PIXELS = {"large": (300, 3000), "small": (80, 700)}  # readable text, not a yellow car
MIN_PLATE_MATCH = {"large": 0.5, "small": 0.8}
VISIT_SECONDS = 600

# Parts a single photo normally shows once; a repeat is worth a look (occlusion or wrong label).
SINGLE_PARTS = {"Front-wheel", "Back-wheel", "Front-door", "Back-door", "Hood", "Roof",
                "Windshield", "Back-windshield", "Front-bumper", "Back-bumper"}  # fmt: skip

# The publisher swapped the two folder names: the vehicle-PART images are in this folder.
CAR_PARTS_SUBSET = "Car damages dataset"


# --------------------------------------------------------------------------- dataset loading
def dataset_root(name: str) -> Path:
    key = f"AUTOINSPECT_{name.upper()}_DATASET_DIR"
    value = os.environ.get(key)
    env_file = REPO / "backend" / ".env"
    if not value and env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith(f"{key}="):
                value = line.split("=", 1)[1].strip()
    if not value:
        raise SystemExit(f"Set {key} in the environment or in backend/.env")
    return Path(value)


def load_car_parts(root: Path) -> dict[str, dict]:
    """Return {relative image path: {split, width, height, objects}} from Supervisely JSON."""
    base = root / CAR_PARTS_SUBSET / "File1"
    images = {}
    for ann in sorted((base / "ann").iterdir()):
        data = json.loads(ann.read_text(encoding="utf-8"))
        objects = [
            {
                "label": o["classTitle"],
                "polygons": [o["points"]["exterior"]],
                "holes": len(o["points"]["interior"]),
            }
            for o in data["objects"]
        ]
        images[f"{CAR_PARTS_SUBSET}/File1/img/{ann.name[:-5]}"] = {
            "split": "all",
            "width": data["size"]["width"],
            "height": data["size"]["height"],
            "objects": objects,
        }
    return images


def load_vehide(root: Path) -> dict[str, dict]:
    images = {}
    for split in ("train", "val"):
        text = (root / "annotations" / f"coco_{split}.json").read_text(encoding="utf-8")
        data = json.loads(text)
        labels = {c["id"]: c["name"] for c in data["categories"]}
        by_id = {}
        for i in data["images"]:
            by_id[i["id"]] = {
                "split": split,
                "width": i["width"],
                "height": i["height"],
                "objects": [],
            }
            images[f"{split}_images/{Path(i['file_name']).name}"] = by_id[i["id"]]
        for a in data["annotations"]:
            seg = a["segmentation"]
            polygons = [list(zip(s[::2], s[1::2], strict=True)) for s in seg if len(s) % 2 == 0]
            by_id[a["image_id"]]["objects"].append(
                {"label": labels[a["category_id"]], "polygons": polygons, "holes": 0}
            )
    return images


LOADERS = {"car_parts": load_car_parts, "vehide": load_vehide}


# --------------------------------------------------------------------------- image scan
def caption_size(width: int, height: int) -> str:
    return "small" if min(width, height) in SMALL_CAPTION_SIDES else "large"


def plate_mask(im: Image.Image, size: str) -> str:
    """Yellow pixels of the caption's plate line as a hexadecimal bit mask."""
    r, g, b = im.convert("RGB").crop(PLATE_BOX[size]).split()
    pixels = zip(r.tobytes(), g.tobytes(), b.tobytes(), strict=True)
    if size == "large":
        bits = ("1" if p > 170 and q > 170 and s < 120 else "0" for p, q, s in pixels)
    else:
        bits = ("1" if min(p, q) > 150 and s < 0.65 * min(p, q) else "0" for p, q, s in pixels)
    return f"{int(''.join(bits), 2):x}"


def inspect_image(data: bytes) -> dict:
    row: dict = {"md5": hashlib.md5(data, usedforsecurity=False).hexdigest(), "error": None}
    if data[:3] == b"\xff\xd8\xff":
        row["jpeg_end_ok"] = data.rstrip(b"\x00")[-2:] == b"\xff\xd9"
    try:
        with Image.open(io.BytesIO(data)) as im:
            row.update(format=im.format, mode=im.mode, width=im.width, height=im.height)
            row["exif_orientation"] = im.getexif().get(0x0112, 1)
            im.load()
            # Missing JPEG data is decoded as flat mid-grey at the bottom right.
            corner = im.convert("RGB").crop((im.width * 3 // 4, im.height - 4, im.width, im.height))
            row["grey_tail"] = all(lo >= 127 and hi <= 129 for lo, hi in corner.getextrema())
            size = caption_size(im.width, im.height)
            row["plate_mask"] = plate_mask(im, size)  # cache only, never written to a report
            grey = im.convert("L")
            small = grey.resize((HASH_SIDE + 1, HASH_SIDE), Image.Resampling.BOX).tobytes()
            row["thumb"] = grey.resize((32, 32), Image.Resampling.BOX).tobytes().hex()
        bits = 0
        for y in range(HASH_SIDE):
            for x in range(HASH_SIDE):
                k = y * (HASH_SIDE + 1) + x
                bits = bits << 1 | (small[k] > small[k + 1])
        row["dhash"] = f"{bits:x}"
    except Exception as exc:  # any decoder failure is a finding, not a crash
        row["error"] = f"{type(exc).__name__}: {exc}"
    return row


def scan_chunk(job: tuple[str, str | None, list[str], float]) -> list[dict]:
    root, archive, names, deadline = job
    rows = []
    zf = zipfile.ZipFile(archive) if archive else None
    try:
        for name in names:
            if time.time() > deadline:
                break
            try:
                data = zf.read(name) if zf else (Path(root) / name).read_bytes()
                row = inspect_image(data)
                if zf and (Path(root) / name).stat().st_size != len(data):
                    row["error"] = "size on disk differs from archive"
            except (OSError, KeyError, zipfile.BadZipFile) as exc:
                row = {"error": f"{type(exc).__name__}: {exc}"}
            rows.append({"name": name, **row})
    finally:
        if zf:
            zf.close()
    return rows


def scan(name: str, root: Path, names: list[str], args: argparse.Namespace) -> dict[str, dict]:
    """Decode every image once; results are cached so an interrupted run continues."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / f"{name}_scan.jsonl"
    rows: dict[str, dict] = {}
    if cache.exists() and not args.rescan:
        for line in cache.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows[row["name"]] = row
    todo = [n for n in names if n not in rows]
    if args.archive:
        with zipfile.ZipFile(args.archive) as zf:
            offset = {i.filename: i.header_offset for i in zf.infolist()}
        todo.sort(key=lambda n: offset.get(n, 0))
    deadline = time.time() + args.time_limit
    jobs = [
        (str(root), args.archive, todo[i : i + 100], deadline) for i in range(0, len(todo), 100)
    ]
    mode = "w" if args.rescan else "a"
    with cache.open(mode, encoding="utf-8") as fh, ProcessPoolExecutor(args.workers) as pool:
        for chunk in pool.map(scan_chunk, jobs):
            for row in chunk:
                rows[row["name"]] = row
                fh.write(json.dumps(row) + "\n")
    left = sum(n not in rows for n in names)
    if left:
        raise SystemExit(f"{name}: time limit reached, {left} images left; run again to continue")
    return {n: rows[n] for n in names}


# --------------------------------------------------------------------------- duplicates
def near_pairs(job: tuple[list[int], list[bytes], int, int]) -> list[tuple[int, int, int, float]]:
    hashes, thumbs, start, step = job
    found = []
    for i in range(start, len(hashes), step):
        a = hashes[i]
        for j in range(i + 1, len(hashes)):
            d = (a ^ hashes[j]).bit_count()
            if d <= MAX_HASH_DISTANCE:
                diff = sum(abs(p - q) for p, q in zip(thumbs[i], thumbs[j], strict=True)) / 1024
                if diff <= MAX_THUMB_DIFF:
                    found.append((i, j, d, round(diff, 2)))
    return found


def group_pairs(pairs: list[tuple]) -> list[list[int]]:
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j, *_ in pairs:
        parent[find(i)] = find(j)
    groups = defaultdict(list)
    for x in list(parent):
        groups[find(x)].append(x)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g))


def readable_plate(name: str, row: dict) -> tuple[float, str, int] | None:
    """(capture time, caption size, plate mask), or None when the photo has no usable caption."""
    when = capture_time(name)
    if when is None or "plate_mask" not in row:
        return None
    size = caption_size(row["width"], row["height"])
    mask = int(row["plate_mask"], 16)
    low, high = PLATE_PIXELS[size]
    return (when.timestamp(), size, mask) if low <= mask.bit_count() <= high else None


def same_vehicle_pairs(
    names: list[str], rows: dict[str, dict]
) -> list[tuple[int, int, float, str]]:
    """Score every pair of photos taken close together: (i, j, score, caption size)."""
    found = []
    for size in PLATE_BOX:
        plates = [(p[0], i, p[2]) for i, n in enumerate(names)
                  if (p := readable_plate(n, rows[n])) and p[1] == size]  # fmt: skip
        plates.sort()
        for a, (ta, i, ma) in enumerate(plates):
            for tb, j, mb in plates[a + 1 :]:
                if tb - ta > VISIT_SECONDS:
                    break
                found.append((i, j, (ma & mb).bit_count() / (ma | mb).bit_count(), size))
    return found


# --------------------------------------------------------------------------- polygons
def polygon_area(p: list) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, [*p[1:], p[0]], strict=True))) / 2


def self_intersects(p: list) -> bool:
    """True when two non-adjacent edges properly cross (touching is allowed)."""
    n = len(p)
    edges = []
    for k in range(n):
        (x1, y1), (x2, y2) = p[k], p[(k + 1) % n]
        edges.append((min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2), x1, y1, x2, y2, k))
    edges.sort()
    for a in range(n):
        _, ahi, aylo, ayhi, ax, ay, bx, by, ka = edges[a]
        for b in range(a + 1, n):
            blo, _, bylo, byhi, cx, cy, dx, dy, kb = edges[b]
            if blo > ahi:
                break
            if bylo > ayhi or byhi < aylo or abs(ka - kb) in (0, 1, n - 1):
                continue
            s1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            s2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
            s3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
            s4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
            if s1 * s2 < 0 and s3 * s4 < 0:
                return True
    return False


def check_objects(item: tuple[str, dict]) -> tuple[list[tuple[str, str]], list[tuple[str, float]]]:
    """Return (issues as (kind, label), object areas as (label, share of image))."""
    _, im = item
    issues, areas, seen = [], [], set()
    w, h = im["width"], im["height"]
    for o in im["objects"]:
        label, total = o["label"], 0.0
        if not o["polygons"]:
            issues.append(("no_polygon", label))
        for p in o["polygons"]:
            if len(p) < 3:
                issues.append(("fewer_than_3_points", label))
                continue
            area = polygon_area(p)
            total += area
            if any(x < -1 or y < -1 or x > w + 1 or y > h + 1 for x, y in p):
                issues.append(("outside_image", label))
            if self_intersects(p):
                issues.append(("self_intersecting", label))
        if total <= TINY_AREA_PX:
            issues.append(("tiny_or_zero_area", label))
        key = (label, json.dumps(o["polygons"]))
        if key in seen:
            issues.append(("repeated_annotation", label))
        seen.add(key)
        areas.append((label, total / (w * h)))
    return issues, areas


# --------------------------------------------------------------------------- report
def summary(values: list[float]) -> dict:
    q = statistics.quantiles(values, n=20)
    return {"min": min(values), "p5": q[0], "median": statistics.median(values), "p95": q[18],
            "max": max(values)}  # fmt: skip


def capture_time(name: str) -> datetime | None:
    m = re.search(r"(\d{8}_\d{6})image", name)
    try:
        return datetime.strptime(m[1], "%d%m%Y_%H%M%S") if m else None
    except ValueError:
        return None


def audit(name: str, images: dict[str, dict], rows: dict[str, dict], workers: int) -> dict:
    names = list(images)
    split = [images[n]["split"] for n in names]
    out: dict = {"dataset": name, "images": len(names), "splits": dict(Counter(split))}

    out["unreadable"] = {n: r["error"] for n, r in rows.items() if r["error"]}
    out["incomplete_jpeg"] = [
        n for n, r in rows.items() if r.get("grey_tail") and r.get("jpeg_end_ok") is not None
    ]
    out["nonstandard_jpeg_end"] = [n for n, r in rows.items() if r.get("jpeg_end_ok") is False]
    ok = {n: r for n, r in rows.items() if not r["error"]}
    out["formats"] = dict(Counter(f"{r['format']}/{r['mode']}" for r in ok.values()))
    out["exif_rotated"] = [n for n, r in ok.items() if r["exif_orientation"] not in (0, 1)]
    out["size_differs_from_annotation"] = [
        n
        for n, r in ok.items()
        if (r["width"], r["height"]) != (images[n]["width"], images[n]["height"])
    ]
    out["width_px"] = summary([r["width"] for r in ok.values()])
    out["height_px"] = summary([r["height"] for r in ok.values()])

    # duplicates
    by_md5 = defaultdict(list)
    for n, r in ok.items():
        by_md5[r["md5"]].append(n)
    out["exact_duplicate_groups"] = [g for g in by_md5.values() if len(g) > 1]
    keys = list(ok)
    hashes = [int(ok[n]["dhash"], 16) for n in keys]
    thumbs = [bytes.fromhex(ok[n]["thumb"]) for n in keys]
    issues: dict[str, Counter] = defaultdict(Counter)
    affected: dict[str, list] = defaultdict(list)
    areas = defaultdict(list)
    with ProcessPoolExecutor(workers) as pool:
        jobs = [(hashes, thumbs, s, workers) for s in range(workers)]
        pairs = sorted(p for part in pool.map(near_pairs, jobs) for p in part)
        for n, (found, sizes) in zip(
            names, pool.map(check_objects, images.items(), chunksize=200), strict=True
        ):
            for kind, label in found:
                issues[kind][label] += 1
            for kind in {k for k, _ in found}:
                affected[kind].append(n)
            for label, share in sizes:
                areas[label].append(share)
    out["near_duplicate_rule"] = {
        "max_hash_distance_of_256": MAX_HASH_DISTANCE, "max_thumbnail_difference": MAX_THUMB_DIFF
    }  # fmt: skip
    out["near_duplicate_pairs"] = [
        {"a": keys[i], "b": keys[j], "hash_distance": d, "thumb_difference": t}
        for i, j, d, t in pairs
    ]
    out["near_duplicate_groups"] = [[keys[k] for k in g] for g in group_pairs(pairs)]
    out["near_duplicate_pairs_across_splits"] = [
        p for p in out["near_duplicate_pairs"] if images[p["a"]]["split"] != images[p["b"]]["split"]
    ]

    # one vehicle in several splits: the model would be tested on cars it has already seen
    if len(set(split)) > 1:
        scored = same_vehicle_pairs(names, rows)
        groups = group_pairs([(i, j) for i, j, s, size in scored if s >= MIN_PLATE_MATCH[size]])
        mixed = [g for g in groups if len({split[k] for k in g}) > 1]
        usable = [images[n]["split"] for n in names if readable_plate(n, rows[n])]
        out["same_vehicle"] = {
            "photos_with_usable_caption_and_time": len(usable),
            "vehicles_with_several_photos": len(groups),
            "vehicles_in_both_train_and_val": len(mixed),
            "val_photos_with_usable_caption": usable.count("val"),
            "val_photos_whose_vehicle_is_in_train": sum(
                split[k] == "val" for g in mixed for k in g
            ),
        }
        out["plate_match_score_histogram"] = {
            size: dict(sorted(Counter(f"{int(s * 10) / 10:.1f}" for *_, s, z in scored
                                      if z == size).items()))
            for size in PLATE_BOX
        }  # fmt: skip
        out["same_vehicle_groups"] = [[names[k] for k in g] for g in groups]

    # annotations
    out["objects"] = sum(len(i["objects"]) for i in images.values())
    out["images_without_objects"] = [n for n in names if not images[n]["objects"]]
    out["objects_with_holes"] = sum(o["holes"] > 0 for i in images.values() for o in i["objects"])
    out["repeated_single_parts"] = {
        n: again
        for n, i in images.items()
        if (again := [c for c, k in Counter(o["label"] for o in i["objects"]).items()
                      if k > 1 and c in SINGLE_PARTS])
    }  # fmt: skip
    per_image = defaultdict(lambda: defaultdict(int))
    for i in images.values():
        for label in {o["label"] for o in i["objects"]}:
            per_image[label][i["split"]] += 1
    out["classes"] = {
        c: {
            "objects": len(a),
            "images_by_split": dict(per_image[c]),
            "median_share_of_image": round(statistics.median(a), 5),
        }
        for c, a in sorted(areas.items(), key=lambda kv: -len(kv[1]))
    }
    out["annotation_issues"] = {
        k: {"count": sum(v.values()), "by_class": dict(v), "images": affected[k]}
        for k, v in sorted(issues.items())
    }
    return out


def to_markdown(r: dict) -> str:
    def n(key: str) -> int:
        return len(r[key])

    lines = [
        f"# Dataset audit: {r['dataset']}",
        "",
        "Generated by `ml/scripts/audit_datasets.py`; do not edit by hand. File lists are in the "
        "JSON file next to this one.",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Images | {r['images']:,} ({', '.join(f'{k} {v:,}' for k, v in r['splits'].items())}) |",
        f"| Annotated objects | {r['objects']:,} in {len(r['classes'])} classes |",
        f"| Formats | {', '.join(f'{k}: {v:,}' for k, v in r['formats'].items())} |",
        f"| Width px (min / median / max) | {r['width_px']['min']} / {r['width_px']['median']:g} / "
        f"{r['width_px']['max']} |",
        f"| Height px (min / median / max) | {r['height_px']['min']} / "
        f"{r['height_px']['median']:g} / {r['height_px']['max']} |",
        f"| Unreadable images | {n('unreadable')} |",
        f"| JPEGs with missing picture data (grey area) | {n('incomplete_jpeg')} |",
        f"| JPEGs with a non-standard end | {n('nonstandard_jpeg_end')} |",
        f"| Images stored rotated (EXIF) | {n('exif_rotated')} |",
        f"| Size differs from annotation file | {n('size_differs_from_annotation')} |",
        f"| Images without objects | {n('images_without_objects')} |",
        f"| Exact duplicate groups | {n('exact_duplicate_groups')} |",
        f"| Near-duplicate candidates | {n('near_duplicate_pairs')} pairs in "
        f"{n('near_duplicate_groups')} groups |",
    ]
    if len(r["splits"]) > 1:
        lines.append(
            f"| Near-duplicate pairs across splits | {n('near_duplicate_pairs_across_splits')} |"
        )
        for k, v in r["same_vehicle"].items():
            lines.append(f"| {k.replace('_', ' ')} | {v:,} |")
    if r["repeated_single_parts"]:
        lines.append(
            f"| Images where a once-only part is labelled twice | {n('repeated_single_parts')} |"
        )
    lines += [
        "",
        "## Annotation issues",
        "",
        "| Issue | Objects / polygons | Images |",
        "|---|---|---|",
    ]
    for k, v in r["annotation_issues"].items():
        lines.append(f"| {k.replace('_', ' ')} | {v['count']:,} | {len(v['images']):,} |")
    if not r["annotation_issues"]:
        lines.append("| none found | 0 | 0 |")
    splits = list(r["splits"])
    lines += [
        "",
        "## Classes",
        "",
        "| Class | Objects | "
        + " | ".join(f"Images ({s})" for s in splits)
        + " | Median share of image |",
        "|---|---|" + "---|" * len(splits) + "---|",
    ]
    for c, v in r["classes"].items():
        counts = " | ".join(f"{v['images_by_split'].get(s, 0):,}" for s in splits)
        lines.append(f"| {c} | {v['objects']:,} | {counts} | {v['median_share_of_image']:.2%} |")
    lines += [
        "",
        "## Limits",
        "",
        "- Whether a label is the *right* label is not measurable by script; it needs people to "
        "review samples.",
        "- Near-duplicates are candidates from image similarity, not confirmed duplicates.",
        "- Same-vehicle matching compares the plate line of the photo caption for photos taken "
        "within 10 minutes. It misses photos without a caption or with a later visit, so the real "
        "overlap can only be larger.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- visual checks
def draw_sheet(root: Path, images: dict[str, dict], names: list[str], target: Path) -> None:
    """Contact sheet with annotation outlines, for human review only (git-ignored)."""
    cell, cols = 480, 4
    sheet = Image.new("RGB", (cell * cols, cell * -(-len(names) // cols)), "white")
    palette = ["red", "lime", "cyan", "yellow", "magenta", "orange", "deepskyblue", "white"]
    labels = sorted({o["label"] for i in images.values() for o in i["objects"]})
    for k, n in enumerate(names):
        with Image.open(root / n) as im:
            pic = im.convert("RGB")
        scale = min(cell / pic.width, (cell - 4) / pic.height)
        pic = pic.resize((int(pic.width * scale), int(pic.height * scale)))
        draw = ImageDraw.Draw(pic)
        for o in images[n]["objects"]:
            colour = palette[labels.index(o["label"]) % len(palette)]
            for p in o["polygons"]:
                pts = [(x * scale, y * scale) for x, y in p]
                if len(pts) > 2:
                    draw.line([*pts, pts[0]], fill=colour, width=2)
                    draw.text(pts[0], o["label"], fill=colour, stroke_width=1, stroke_fill="black")
        sheet.paste(pic, (k % cols * cell, k // cols * cell))
    sheet.save(target, quality=88)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dataset", choices=LOADERS)
    parser.add_argument("--archive", help="original zip to read image bytes from")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--time-limit", type=float, default=3600, help="seconds for the scan")
    parser.add_argument("--rescan", action="store_true", help="ignore the scan cache")
    args = parser.parse_args()

    start = time.time()
    root = dataset_root(args.dataset)
    images = LOADERS[args.dataset](root)
    rows = scan(args.dataset, root, list(images), args)
    print(f"{args.dataset}: scanned {len(rows)} images, {time.time() - start:.0f}s", flush=True)
    result = audit(args.dataset, images, rows, args.workers)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = REPORT_DIR / args.dataset
    out.with_suffix(".json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    out.with_suffix(".md").write_text(to_markdown(result), encoding="utf-8")

    rng = random.Random(0)  # noqa: S311 - fixed seed for a repeatable sample
    draw_sheet(root, images, rng.sample(list(images), 12), CACHE_DIR / f"{args.dataset}_sample.jpg")
    if result["incomplete_jpeg"]:
        target = CACHE_DIR / f"{args.dataset}_incomplete.jpg"
        draw_sheet(root, images, result["incomplete_jpeg"][:16], target)
    if result["repeated_single_parts"]:
        target = CACHE_DIR / f"{args.dataset}_repeated_parts.jpg"
        draw_sheet(root, images, list(result["repeated_single_parts"])[:16], target)
    mixed = [
        g for g in result.get("same_vehicle_groups", []) if len({images[n]["split"] for n in g}) > 1
    ]
    if mixed:
        shown = []
        for g in rng.sample(mixed, min(6, len(mixed))):
            shown += [next(n for n in g if images[n]["split"] == s) for s in ("train", "val")]
        draw_sheet(root, images, shown, CACHE_DIR / f"{args.dataset}_same_vehicle.jpg")
    pairs = result["near_duplicate_pairs_across_splits"] or result["near_duplicate_pairs"]
    if pairs:
        loosest = sorted(pairs, key=lambda p: -p["hash_distance"])[:4]
        chosen = loosest + rng.sample(pairs, min(4, len(pairs)))
        shown = [n for p in chosen for n in (p["a"], p["b"])]
        draw_sheet(root, images, shown, CACHE_DIR / f"{args.dataset}_near_duplicates.jpg")
    print(f"{args.dataset}: done in {time.time() - start:.0f}s -> {out}.md")


if __name__ == "__main__":
    main()
