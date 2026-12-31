"""Train and evaluate one segmentation model (checklist phases 05 to 07).

    python ml/scripts/train.py train car_parts --runs RUNS [--name NAME] [--set epochs=50 ...]
    python ml/scripts/train.py resume RUNS/car_parts/NAME       continue an interrupted run
    python ml/scripts/train.py evaluate RUNS/car_parts/NAME --split val
    python ml/scripts/train.py smoke car_parts --runs RUNS      tiny run that only tests the setup
    python ml/scripts/train.py bundle                           ml_code.zip for the Colab notebook

Every run folder gets ``run.json``: settings, seed, split hash, code version, library versions and
hardware. Metrics are only ever written by ``evaluate``, to ``metrics_<split>.json``. A smoke run is
marked as such and cannot be evaluated on the test split.

The confidence threshold is chosen on val (highest mean F1) and stored in ``metrics_val.json``. The
test split is measured at that same threshold; Ultralytics alone would choose a new one on test.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import shutil
import subprocess
import zipfile
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ML = Path(__file__).resolve().parents[1]
DATASETS = ("car_parts", "vehide")


def sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def manifest_hash(dataset: str) -> str:
    """Hash of the split file; line endings are normalised because git may change them."""
    data = (ML / "configs" / "splits" / f"{dataset}.csv").read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def code_version() -> str:
    stored = ML / "CODE_VERSION"
    if stored.exists():
        return stored.read_text(encoding="utf-8").strip()
    git = shutil.which("git") or shutil.which(r"C:\Program Files\Git\cmd\git.exe")
    if not git:
        return "unknown (git not found)"
    try:
        found = subprocess.run(  # noqa: S603 - fixed arguments
            [git, "describe", "--always", "--dirty"],
            cwd=ML, capture_output=True, text=True, check=True, timeout=30,
        )  # fmt: skip
    except (subprocess.SubprocessError, OSError):
        return "unknown (not a git checkout)"
    return found.stdout.strip()


def unpack(dataset: str, archive: Path, target: Path, per_split: int | None = None) -> Path:
    """Unpack the converted archive and return a data.yaml with an absolute path."""
    folder = target / (dataset if per_split is None else f"{dataset}_smoke")
    stamp = folder / ".complete"
    key = f"{archive.stat().st_size} {per_split}"
    if not stamp.exists() or stamp.read_text(encoding="utf-8") != key:
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as zf:
            members = zf.namelist()
            if per_split is not None:
                rng = random.Random(0)  # noqa: S311 - repeatable sample
                members = ["data.yaml"]
                for split in ("train", "val", "test"):
                    images = [n for n in zf.namelist() if n.startswith(f"images/{split}/")]
                    for n in rng.sample(images, min(per_split, len(images))):
                        members += [n, f"labels/{split}/{Path(n).stem}.txt"]
            zf.extractall(folder, members)
        stamp.write_text(key, encoding="utf-8")
    text = (folder / "data.yaml").read_text(encoding="utf-8")
    local = folder / "data.local.yaml"
    local.write_text(f"path: {folder.resolve().as_posix()}\n{text}", encoding="utf-8")
    return local


def describe_run(dataset: str, settings: dict, archive: Path, *, smoke: bool) -> dict:
    import torch
    import ultralytics

    gpu = torch.cuda.is_available()
    return {
        "dataset": dataset,
        "purpose": "smoke test, not a result" if smoke else "training",
        "started": datetime.now(UTC).isoformat(timespec="seconds"),
        "settings": settings,
        "split_sha256": manifest_hash(dataset),
        "archive_sha256": sha256(archive),
        "code_version": code_version(),
        "train_script_sha256": sha256(Path(__file__)),  # git does not report untracked files
        "python": platform.python_version(),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "ultralytics": ultralytics.__version__,
        "device": torch.cuda.get_device_name(0) if gpu else "cpu",
        "gpu_memory_gb": round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1)
        if gpu
        else None,
    }


def parse_overrides(items: list[str]) -> dict:
    import yaml

    result = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep:
            raise SystemExit(f"--set expects key=value, got {item!r}")
        result[key] = yaml.safe_load(value)
    return result


def train(args: argparse.Namespace, *, smoke: bool) -> Path:
    import yaml
    from ultralytics import YOLO

    archive = args.archive or ML / "data" / "prepared" / f"{args.dataset}.zip"
    text = (ML / "configs" / "train" / f"{args.dataset}.yaml").read_text(encoding="utf-8")
    settings = yaml.safe_load(text)
    if smoke:
        # From the architecture file: no pretrained weights are downloaded for a setup test.
        settings |= {"model": "yolo26n-seg.yaml", "epochs": 1, "imgsz": 320, "batch": 2,
                     "workers": 0, "save_period": -1, "pretrained": False}  # fmt: skip
    settings |= parse_overrides(args.set)
    data = unpack(args.dataset, archive, args.unpack_to, per_split=8 if smoke else None)

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    run = (
        args.runs / args.dataset / (args.name or f"{'smoke' if smoke else 'run'}-{stamp}")
    ).resolve()
    if run.exists():
        raise SystemExit(f"{run} exists already; use another --name or the resume command")
    run.mkdir(parents=True)
    info = describe_run(args.dataset, settings, archive, smoke=smoke)
    (run / "run.json").write_text(json.dumps(info, indent=1), encoding="utf-8")

    options = {k: v for k, v in settings.items() if k != "model"}
    model = YOLO(settings["model"], task="segment")
    model.train(data=str(data), project=str(run.parent), name=run.name, exist_ok=True, **options)
    return run


def resume(args: argparse.Namespace) -> None:
    from ultralytics import YOLO

    info = json.loads((args.run / "run.json").read_text(encoding="utf-8"))
    archive = args.archive or ML / "data" / "prepared" / f"{info['dataset']}.zip"
    smoke = info["purpose"] != "training"
    data = unpack(info["dataset"], archive, args.unpack_to, per_split=8 if smoke else None)
    YOLO(str(args.run / "weights" / "last.pt")).train(resume=True, data=str(data))


ClassMasks = dict[int, Any]  # class number -> boolean mask, all objects of the class together


def label_masks(label: Path, height: int, width: int) -> ClassMasks:
    """The labelled area of every class in one photo, drawn from a YOLO polygon file."""
    import cv2
    import numpy as np

    drawn: ClassMasks = {}
    for line in label.read_text(encoding="utf-8").splitlines():
        number, *points = line.split()
        polygon = np.array(points, dtype=float).reshape(-1, 2) * (width, height)
        mask = drawn.setdefault(int(number), np.zeros((height, width), np.uint8))
        cv2.fillPoly(mask, [polygon.round().astype(np.int32)], 1)
    return {c: m.astype(bool) for c, m in drawn.items()}


def class_iou(pairs: Iterable[tuple[ClassMasks, ClassMasks]]) -> dict[int, float]:
    """Mask IoU per class: shared pixels / pixels in either mask, summed over all photos.

    ``pairs`` holds (labelled, predicted) masks per photo. Classes without a label are left out.
    """
    shared: dict[int, int] = {}
    either: dict[int, int] = {}
    labelled: set[int] = set()
    for truth, found in pairs:
        labelled |= truth.keys()
        for c in truth.keys() | found.keys():
            if c in truth and c in found:
                both = int((truth[c] & found[c]).sum())
                total = int((truth[c] | found[c]).sum())
            else:
                both, total = 0, int((truth[c] if c in truth else found[c]).sum())
            shared[c] = shared.get(c, 0) + both
            either[c] = either.get(c, 0) + total
    return {c: shared[c] / either[c] if either[c] else 0.0 for c in sorted(labelled)}


def photo_pairs(
    folder: Path, split: str, predict: Callable[[Path], tuple[tuple[int, int], ClassMasks]]
) -> Iterable[tuple[ClassMasks, ClassMasks]]:
    for image in sorted((folder / "images" / split).iterdir()):
        (height, width), found = predict(image)
        yield label_masks(folder / "labels" / split / f"{image.stem}.txt", height, width), found


def predictor(
    weights: Path, imgsz: int, threshold: float
) -> Callable[[Path], tuple[tuple[int, int], ClassMasks]]:
    from ultralytics import YOLO

    model = YOLO(str(weights))

    def predict(image: Path) -> tuple[tuple[int, int], ClassMasks]:
        result = model.predict(
            str(image), imgsz=imgsz, conf=threshold, retina_masks=True, verbose=False
        )[0]
        found: ClassMasks = {}
        if result.masks is not None:
            classes = result.boxes.cls.int().tolist()
            for c, mask in zip(classes, result.masks.data.cpu().numpy() > 0.5, strict=True):
                found[c] = found[c] | mask if c in found else mask
        return result.orig_shape, found

    return predict


def val_threshold(run: Path, weights_sha256: str) -> float:
    """The threshold chosen on val, required before the test split is opened."""
    path = run / "metrics_val.json"
    stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if stored.get("weights_sha256") != weights_sha256 or "score_threshold" not in stored:
        raise SystemExit("evaluate this run on val first; the test uses the threshold chosen there")
    return float(stored["score_threshold"])


def evaluate(args: argparse.Namespace) -> dict:
    from ultralytics import YOLO
    from ultralytics.utils.metrics import smooth

    info = json.loads((args.run / "run.json").read_text(encoding="utf-8"))
    smoke = info["purpose"] != "training"
    if smoke and args.split == "test":
        raise SystemExit("a smoke run is not evaluated on the test split")
    target = args.run / f"metrics_{args.split}.json"
    if args.split == "test" and target.exists():
        raise SystemExit("the test split was already used for this run; see metrics_test.json")
    if info["split_sha256"] != manifest_hash(info["dataset"]):
        raise SystemExit("the split changed after this run was trained")

    weights = args.run / "weights" / "best.pt"
    weights_sha256 = sha256(weights)
    fixed = val_threshold(args.run, weights_sha256) if args.split == "test" else None

    archive = args.archive or ML / "data" / "prepared" / f"{info['dataset']}.zip"
    data = unpack(info["dataset"], archive, args.unpack_to, per_split=8 if smoke else None)
    metrics = YOLO(str(weights)).val(
        data=str(data), split=args.split, imgsz=info["settings"]["imgsz"], batch=args.batch,
        workers=0, project=str(args.run), name=f"eval_{args.split}", exist_ok=True,
    )  # fmt: skip
    seg = metrics.seg
    # The curves hold one value per threshold in seg.px (0 to 1). On val this is the point
    # Ultralytics reports itself.
    at = (
        int(smooth(seg.f1_curve.mean(0), 0.1).argmax())
        if fixed is None
        else int(abs(seg.px - fixed).argmin())
    )
    threshold = max(float(seg.px[at]), 0.001)
    iou = class_iou(
        photo_pairs(
            data.parent, args.split, predictor(weights, info["settings"]["imgsz"], threshold)
        )
    )
    result = {
        "dataset": info["dataset"],
        "split": args.split,
        "purpose": info["purpose"],
        "evaluated": datetime.now(UTC).isoformat(timespec="seconds"),
        "weights_sha256": weights_sha256,
        "score_threshold": threshold,
        "score_threshold_chosen_on": "val",
        "mask_map50_95": float(seg.map),
        "mask_map50": float(seg.map50),
        "mask_precision": float(seg.p_curve[:, at].mean()),
        "mask_recall": float(seg.r_curve[:, at].mean()),
        "mask_f1": float(seg.f1_curve[:, at].mean()),
        "mask_iou": sum(iou.values()) / len(iou),
        "classes": {
            metrics.names[int(c)]: {
                "precision": float(seg.p_curve[k, at]),
                "recall": float(seg.r_curve[k, at]),
                "f1": float(seg.f1_curve[k, at]),
                "iou": iou[int(c)],
                "map50": float(seg.ap50[k]),
                "map50_95": float(seg.ap[k]),
            }
            for k, c in enumerate(seg.ap_class_index)
        },
    }
    target.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def bundle() -> Path:
    """Code and configs needed on Colab; the code version is stored because git is not there."""
    target = ML / "data" / "prepared" / "ml_code.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    files = [*sorted((ML / "scripts").glob("*.py")), *sorted((ML / "configs").rglob("*.*"))]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in [*files, ML / "requirements-train.txt"]:
            zf.write(f, f"ml/{f.relative_to(ML).as_posix()}")
        zf.writestr("ml/CODE_VERSION", code_version())
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("train", "smoke", "resume", "evaluate"):
        sub = commands.add_parser(command)
        sub.add_argument("--archive", type=Path, help="converted zip; default ml/data/prepared")
        sub.add_argument("--unpack-to", type=Path, default=ML / "data" / "unpacked")
        if command in ("train", "smoke"):
            sub.add_argument("dataset", choices=DATASETS)
            sub.add_argument("--runs", type=Path, default=ML / "runs")
            sub.add_argument("--name")
            sub.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE")
        else:
            sub.add_argument("run", type=Path)
        if command == "evaluate":
            sub.add_argument("--split", choices=["val", "test"], default="val")
            sub.add_argument("--batch", type=int, default=8)
    commands.add_parser("bundle")
    args = parser.parse_args()
    if args.command == "bundle":
        print(bundle())
    elif args.command == "evaluate":
        print(json.dumps(evaluate(args), indent=1))
    elif args.command == "resume":
        resume(args)
    else:
        print(train(args, smoke=args.command == "smoke"))


if __name__ == "__main__":
    main()
