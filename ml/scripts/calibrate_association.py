"""Choose the two limits that link a damage to a part, on validation photos only.

No dataset has labels for parts and damages on the same photo. Real damage outlines (VehiDE, val)
are therefore laid on the labelled parts of real photos (Car Parts, val), and the parts are
PREDICTED by the trained model. Each photo is also cropped 2, 3 and 4 times closer, because damage
photos are close-ups. A link is right when at least half of the damage lies in the labels of the
linked part.

The limits with the best (right - wrong) share are taken; a damage left open counts as zero. The
result is also checked on photos that were not used for the choice (5 groups of photos).

Run with the worker's Python (backend/.venv-worker), from the repository root:
    python ml/scripts/calibrate_association.py ml/runs/car_parts/closeup-1 ml/reports/association
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import re
import sys
import zipfile
from pathlib import Path

os.environ["YOLO_OFFLINE"] = "true"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from app.pipeline.association import AssociationConfig, associate  # noqa: E402
from app.pipeline.segmenter import SegmenterSpec, YoloSegmenter  # noqa: E402
from PIL import Image  # noqa: E402

PREPARED = ROOT / "ml/data/prepared"
PANELS = {
    "Front-door",
    "Back-door",
    "Fender",
    "Quarter-panel",
    "Hood",
    "Trunk",
    "Front-bumper",
    "Back-bumper",
    "Roof",
    "Rocker-panel",
}
ZOOMS = (1, 2, 3, 4)
COVERAGES = [round(0.1 * i, 1) for i in range(1, 10)]
MARGINS = [0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
FOLDS = 5
LIST_ALL = AssociationConfig(min_coverage=1e-9, min_margin=1e-9)  # keeps every candidate


def class_names(archive: zipfile.ZipFile) -> dict[int, str]:
    text = archive.read("data.yaml").decode()  # written by prepare_datasets.py
    return {int(k): v for k, v in re.findall(r"^\s+(\d+): (\S+)", text, re.M)}


def val_photos(archive: zipfile.ZipFile) -> list[str]:
    return sorted(
        n for n in archive.namelist() if n.startswith("images/val/") and not n.endswith("/")
    )


def polygons(archive: zipfile.ZipFile, image: str) -> list[tuple[int, np.ndarray]]:
    text = archive.read(f"labels/val/{Path(image).stem}.txt").decode()
    rows = (line.split() for line in text.splitlines() if line.strip())
    return [(int(c), np.array(p, dtype=float).reshape(-1, 2)) for c, *p in rows]


def draw(points: np.ndarray, height: int, width: int) -> np.ndarray:
    mask = np.zeros((height, width), np.uint8)
    cv2.fillPoly(mask, [points.round().astype(np.int32)], 1)
    return mask.astype(bool)


def judge(row: dict, coverage: float, margin: float) -> str:
    """The rule of app.pipeline.association, on stored candidates."""
    found = row["candidates"]
    if not found or found[0][1] < coverage:
        return "open"
    if len(found) > 1 and found[0][1] - found[1][1] < margin:
        return "open"
    return "right" if row["truth"].get(found[0][0], 0.0) >= 0.5 else "wrong"


def shares(rows: list[dict], coverage: float, margin: float) -> dict[str, float]:
    seen = [judge(r, coverage, margin) for r in rows]
    return {k: seen.count(k) / len(seen) for k in ("right", "wrong", "open")}


def best_limits(rows: list[dict]) -> tuple[float, float]:
    def score(limits: tuple[float, float]) -> tuple[float, float, float]:
        s = shares(rows, *limits)
        return (round(s["right"] - s["wrong"], 9), *limits)  # a tie goes to the stricter limits

    return max(((c, m) for c in COVERAGES for m in MARGINS), key=score)


def collect(run: Path, per_view: int, seed: int) -> list[dict]:
    threshold = json.loads((run / "metrics_val.json").read_text())["score_threshold"]
    size = json.loads((run / "run.json").read_text())["settings"]["imgsz"]
    model = YoloSegmenter(SegmenterSpec(run / "weights/best.pt", size, threshold))
    rng, rows = random.Random(seed), []  # noqa: S311
    with (
        zipfile.ZipFile(PREPARED / "car_parts.zip") as parts_zip,
        zipfile.ZipFile(PREPARED / "vehide.zip") as damage_zip,
    ):
        names, damage_photos = class_names(parts_zip), val_photos(damage_zip)
        glass = {c for c, n in class_names(damage_zip).items() if n == "shattered_glass"}

        def outline() -> np.ndarray:
            while True:
                found = [
                    p for c, p in polygons(damage_zip, rng.choice(damage_photos)) if c not in glass
                ]
                if found:
                    return rng.choice(found)

        for photo in val_photos(parts_zip):
            pixels = np.array(Image.open(io.BytesIO(parts_zip.read(photo))).convert("RGB"))
            height, width = pixels.shape[:2]
            labels: dict[str, np.ndarray] = {}
            for c, p in polygons(parts_zip, photo):
                mask = draw(p * (width, height), height, width)
                labels[names[c]] = labels.get(names[c], False) | mask
            panels = sorted(n for n, m in labels.items() if n in PANELS and m.any())
            if not panels:
                continue
            car = np.logical_or.reduce(list(labels.values()))
            for zoom in ZOOMS:
                ys, xs = np.nonzero(labels[rng.choice(panels)])
                i, h, w = rng.randrange(len(ys)), height // zoom, width // zoom
                top = min(max(int(ys[i]) - h // 2, 0), height - h)
                left = min(max(int(xs[i]) - w // 2, 0), width - w)
                view = np.s_[top : top + h, left : left + w]
                spots = np.argwhere(np.logical_or.reduce([labels[n][view] for n in panels]))
                damages = []
                for _ in range(per_view):
                    shape = outline()
                    y, x = spots[rng.randrange(len(spots))]
                    points = (shape - (shape.min(0) + shape.max(0)) / 2) * (w, h) + (x, y)
                    # A damage does not continue beside the car.
                    mask = draw(points, h, w) & car[view]
                    if mask.any():
                        damages.append(mask)
                parts = model.predict(pixels[view].copy())
                links = associate(
                    damages, [(model.class_map[p.class_index], p.mask) for p in parts], LIST_ALL
                )
                for mask, link in zip(damages, links, strict=True):
                    rows.append(
                        {
                            "photo": photo,
                            "zoom": zoom,
                            "area": float(mask.mean()),
                            "truth": {
                                n: float((mask & m[view]).sum() / mask.sum())
                                for n, m in labels.items()
                                if (mask & m[view]).any()
                            },
                            "candidates": [
                                [c.part_label, c.damage_coverage] for c in link.candidates
                            ],
                        }
                    )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run", type=Path, help="run folder of the parts model")
    parser.add_argument("out", type=Path, help="folder for association.json and report.json")
    parser.add_argument("--per-view", type=int, default=5, help="damages laid on each view")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--rows", type=Path, help="also write every single damage to this file")
    args = parser.parse_args()

    rows = collect(args.run, args.per_view, args.seed)
    coverage, margin = best_limits(rows)
    photos = sorted({r["photo"] for r in rows})
    random.Random(args.seed).shuffle(photos)  # noqa: S311
    unseen, chosen = [], []
    for k in range(FOLDS):
        held = set(photos[k::FOLDS])
        limits = best_limits([r for r in rows if r["photo"] not in held])
        chosen.append(limits)
        unseen += [judge(r, *limits) for r in rows if r["photo"] in held]
    report = {
        "purpose": "association limits",
        "split": "val",
        "method": "real damage outlines laid on labelled parts; parts predicted; "
        "right - wrong maximised",
        "parts_weights_sha256": hashlib.sha256(
            (args.run / "weights/best.pt").read_bytes()
        ).hexdigest(),
        "seed": args.seed,
        "photos": len(photos),
        "damages": len(rows),
        "limits": {"min_coverage": coverage, "min_margin": margin},
        "result": shares(rows, coverage, margin),
        "strongest_part_always": shares(rows, 1e-9, 1e-9),
        "unseen_photos": {k: unseen.count(k) / len(unseen) for k in ("right", "wrong", "open")},
        "limits_per_group": chosen,
        "by_zoom": {
            z: shares([r for r in rows if r["zoom"] == z], coverage, margin) for z in ZOOMS
        },
        "grid": [
            {"min_coverage": c, "min_margin": m, **shares(rows, c, m)}
            for c in COVERAGES
            for m in MARGINS
        ],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "association.json").write_text(json.dumps(report["limits"], indent=1) + "\n")
    (args.out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    if args.rows:
        args.rows.write_text(json.dumps(rows))
    print(json.dumps({k: v for k, v in report.items() if k != "grid"}, indent=1))


if __name__ == "__main__":
    main()
