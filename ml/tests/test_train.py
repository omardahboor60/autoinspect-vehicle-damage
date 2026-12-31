"""Tests for the training script that need neither a GPU nor the training packages."""

import argparse
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import train


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    path = tmp_path / "car_parts.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("data.yaml", "train: images/train\n")
        for split in ("train", "val", "test"):
            for k in range(5):
                zf.writestr(f"images/{split}/{k}.jpg", b"x")
                zf.writestr(f"labels/{split}/{k}.txt", "0 0 0 1 0 1 1\n")
    return path


def test_unpack_writes_an_absolute_path(archive: Path, tmp_path: Path) -> None:
    data = train.unpack("car_parts", archive, tmp_path / "out")
    root = Path(data.read_text(encoding="utf-8").splitlines()[0].removeprefix("path: "))
    assert root.is_absolute()
    assert len(list((root / "images" / "train").iterdir())) == 5


def test_smoke_unpack_takes_a_few_matching_pairs(archive: Path, tmp_path: Path) -> None:
    root = train.unpack("car_parts", archive, tmp_path / "out", per_split=2).parent
    for split in ("train", "val", "test"):
        images = {p.stem for p in (root / "images" / split).iterdir()}
        assert len(images) == 2
        assert images == {p.stem for p in (root / "labels" / split).iterdir()}


def test_overrides_keep_their_type() -> None:
    pytest.importorskip("yaml")
    assert train.parse_overrides(["epochs=5", "lr0=0.01", "cache=true"]) == {
        "epochs": 5,
        "lr0": 0.01,
        "cache": True,
    }
    with pytest.raises(SystemExit):
        train.parse_overrides(["epochs"])


def run_folder(tmp_path: Path, **changes: str) -> argparse.Namespace:
    info = {
        "dataset": "car_parts",
        "purpose": "training",
        "split_sha256": train.manifest_hash("car_parts"),
    }
    (tmp_path / "run.json").write_text(json.dumps(info | changes), encoding="utf-8")
    return argparse.Namespace(run=tmp_path, split="test", archive=None, unpack_to=tmp_path, batch=1)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"purpose": "smoke test, not a result"}, "smoke run"),
        ({"split_sha256": "other"}, "split changed"),
    ],
)
def test_evaluation_is_refused(tmp_path: Path, changes: dict[str, str], message: str) -> None:
    pytest.importorskip("ultralytics")
    with pytest.raises(SystemExit, match=message):
        train.evaluate(run_folder(tmp_path, **changes))


def test_iou_counts_all_photos_together(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    for kind in ("images", "labels"):
        (tmp_path / kind / "val").mkdir(parents=True)
    # Photo a: class 0 fills the left half. Photo b: class 0 fills everything, class 1 is missed.
    square = "0 0 1 0 1 1 0 1"
    for name, text in (("a", "0 0 0 0.49 0 0.49 1 0 1"), ("b", f"0 {square}\n1 {square}")):
        (tmp_path / "images" / "val" / f"{name}.jpg").write_bytes(b"x")
        (tmp_path / "labels" / "val" / f"{name}.txt").write_text(text, encoding="utf-8")

    def predict(image: Path) -> tuple[tuple[int, int], dict]:
        full = np.ones((100, 100), bool)
        # Class 2 is a false detection of a class that has no label anywhere.
        return (100, 100), {0: full, 2: full} if image.stem == "a" else {0: full}

    iou = train.class_iou(train.photo_pairs(tmp_path, "val", predict))
    assert iou == {0: pytest.approx(0.75, abs=0.01), 1: 0.0}


def test_test_split_needs_the_threshold_from_val(tmp_path: Path) -> None:
    metrics = tmp_path / "metrics_val.json"
    with pytest.raises(SystemExit, match="on val first"):
        train.val_threshold(tmp_path, "abc")
    metrics.write_text(json.dumps({"weights_sha256": "other", "score_threshold": 0.3}))
    with pytest.raises(SystemExit, match="on val first"):
        train.val_threshold(tmp_path, "abc")
    metrics.write_text(json.dumps({"weights_sha256": "abc", "score_threshold": 0.3}))
    assert train.val_threshold(tmp_path, "abc") == 0.3


def test_test_split_is_used_once_per_run(tmp_path: Path) -> None:
    pytest.importorskip("ultralytics")
    args = run_folder(tmp_path)
    (tmp_path / "metrics_test.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="already used"):
        train.evaluate(args)
