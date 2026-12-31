"""Collect damages for the severity rating by people, and write an offline rating page.

The ratio must be the one the application computes, so the damages and parts come from the models
and limits that are active in its database. Only VehiDE validation photos are used. The raters see
the photo, the damage type and the part. They do not see the ratio, the model score or each other.

The pictures must stay on this computer (VehiDE licence): OUT has to be outside the repository.

Run with the worker's Python (backend/.venv-worker), from the repository root:
    python ml/scripts/severity_cases.py D:/datasets/severity-rating
"""

from __future__ import annotations

import argparse
import io
import json
import os
import random
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

os.environ["YOLO_OFFLINE"] = "true"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from app.models import ModelVersion  # noqa: E402
from app.models.enums import ModelTask, ModelVersionStatus  # noqa: E402
from app.pipeline.association import AssociationConfig, associate  # noqa: E402
from app.pipeline.masks import area  # noqa: E402
from app.pipeline.segmenter import YoloSegmenter  # noqa: E402
from app.services.model_registry import load_segmenter  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

DATA = ROOT / "backend/data"
PAGE = Path(__file__).with_name("severity_page.html")
SIDE = 1000
RED, BLUE = (0, 0, 255), (238, 211, 34)  # BGR


def outline(view: np.ndarray, mask: np.ndarray, colour: tuple[int, int, int], thick: int) -> None:
    small = cv2.resize(mask.astype(np.uint8), view.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    edges, _ = cv2.findContours(small, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(view, edges, -1, colour, thick)


def collect(photos: int, seed: int, folder: Path) -> tuple[list[dict], dict[str, str]]:
    engine = create_engine(
        f"sqlite:///file:{(DATA / 'autoinspect.db').as_posix()}?mode=ro&uri=true"
    )
    with Session(engine) as session:
        rows = session.scalars(
            select(ModelVersion).where(ModelVersion.status == ModelVersionStatus.ACTIVE)
        )
        active = {row.task: row for row in rows}
        part_model = load_segmenter(
            active[ModelTask.PART_SEGMENTATION], DATA / "models", YoloSegmenter
        )
        damage_model = load_segmenter(
            active[ModelTask.DAMAGE_SEGMENTATION], DATA / "models", YoloSegmenter
        )
        limits = AssociationConfig.model_validate(active[ModelTask.ASSOCIATION_CONFIG].config)
        versions = {str(task.value): f"{row.name} {row.version}" for task, row in active.items()}
    cases = []
    with zipfile.ZipFile(ROOT / "ml/data/prepared/vehide.zip") as archive:
        names = sorted(
            n for n in archive.namelist() if n.startswith("images/val/") and not n.endswith("/")
        )
        for index, name in enumerate(random.Random(seed).sample(names, photos)):  # noqa: S311
            pixels = np.array(Image.open(io.BytesIO(archive.read(name))).convert("RGB"))
            damages = damage_model.predict(pixels)
            parts = part_model.predict(pixels) if damages else []
            labels = [part_model.class_map[p.class_index] for p in parts]
            links = associate(
                [d.mask for d in damages],
                [(label, p.mask) for label, p in zip(labels, parts, strict=True)],
                limits,
            )
            for damage, link in zip(damages, links, strict=True):
                if link.part_ref is None or link.intersection_px is None:
                    continue
                part = parts[link.part_ref].mask
                view = pixels[..., ::-1].copy()
                scale = SIDE / max(view.shape[:2])
                if scale < 1:
                    view = cv2.resize(view, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                key = f"{len(cases):03d}"
                cv2.imwrite(str(folder / f"{key}_photo.jpg"), view)
                outline(view, part, BLUE, 2)
                outline(view, damage.mask, RED, 3)
                cv2.imwrite(str(folder / f"{key}_marked.jpg"), view)
                cases.append(
                    {
                        "key": key,
                        "photo": name,
                        "damage": damage_model.class_map[damage.class_index],
                        "part": labels[link.part_ref],
                        "ratio": link.intersection_px / area(part),
                        "damage_score": damage.confidence,
                        "coverage": link.damage_coverage,
                    }
                )
            if index % 50 == 49:
                print(index + 1, "photos,", len(cases), "linked damages", flush=True)
    return cases, versions


def choose(cases: list[dict], count: int, seed: int) -> list[dict]:
    """Every damage type in turn, spread over its ratios; one damage per photo if possible."""
    rng = random.Random(seed)  # noqa: S311
    waiting: dict[str, list[dict]] = defaultdict(list)
    for case in cases:
        waiting[case["damage"]].append(case)
    share = -(-count // len(waiting))
    queues = {}
    for kind, items in waiting.items():
        items.sort(key=lambda c: c["ratio"])
        bins = [list(b) for b in np.array_split(np.array(items, dtype=object), share) if len(b)]
        first = [rng.choice(b) for b in bins]
        rng.shuffle(first)
        rest = [c for c in items if c not in first]
        rng.shuffle(rest)
        queues[kind] = first + rest
    chosen: list[dict] = []
    for one_per_photo in (True, False):
        progress = True
        while len(chosen) < count and progress:
            progress = False
            for queue in queues.values():
                used = {c["photo"] for c in chosen}
                free = [c for c in queue if not one_per_photo or c["photo"] not in used]
                if free and len(chosen) < count:
                    chosen.append(free[0])
                    queue.remove(free[0])
                    progress = True
    return chosen


def write_page(out: Path, private: dict) -> None:
    """The page gets nothing that hints at the answer, so no ratio and no score."""
    shown = [{k: c[k] for k in ("key", "damage", "part")} for c in private["cases"]]
    study = {"study": private["study"], "cases": shown, "again": private["repeats"]}
    text = PAGE.read_text(encoding="utf-8").replace("/*STUDY*/", json.dumps(study))
    (out / "rate.html").write_text(text, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("out", type=Path)
    parser.add_argument("--photos", type=int, default=260)
    parser.add_argument("--cases", type=int, default=60)
    parser.add_argument("--repeats", type=int, default=6, help="shown twice, to test the rater")
    parser.add_argument("--seed", type=int, default=9)
    parser.add_argument("--page-only", action="store_true", help="write the page again")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        parser.error("the pictures must not be written into the repository")
    if args.page_only:
        write_page(out, json.loads((out / "cases.json").read_text(encoding="utf-8")))
        return
    folder = out / "pictures"
    folder.mkdir(parents=True, exist_ok=False)  # never mix with pictures of an earlier selection
    cases, versions = collect(args.photos, args.seed, folder)
    chosen = choose(cases, args.cases, args.seed)
    keep = {c["key"] for c in chosen}
    for file in folder.iterdir():
        if file.name[:3] not in keep:
            file.unlink()
    repeats = [c["key"] for c in random.Random(args.seed).sample(chosen, args.repeats)]  # noqa: S311
    private = {
        "study": f"severity-{args.seed}-{len(chosen)}",
        "split": "val",
        "seed": args.seed,
        "photos_searched": args.photos,
        "linked_damages": len(cases),
        "versions": versions,
        "repeats": repeats,
        "cases": chosen,
    }
    write_page(out, private)
    (out / "cases.json").write_text(json.dumps(private, indent=1) + "\n", encoding="utf-8")
    print(len(cases), "linked damages,", len(chosen), "chosen from")
    print(len({c["photo"] for c in chosen}), "photos;", dict(Counter(c["damage"] for c in chosen)))
    print("parts:", dict(Counter(c["part"] for c in chosen)))
    print(
        "ratio quantiles 0/25/50/75/100:",
        np.quantile([c["ratio"] for c in chosen], [0, 0.25, 0.5, 0.75, 1]).round(3),
    )


if __name__ == "__main__":
    main()
