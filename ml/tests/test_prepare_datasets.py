"""Tests for the split and conversion rules, on small made-up inputs.

    backend\\.venv\\Scripts\\python.exe -m pytest ml/tests

The last group checks the frozen manifests in ml/configs/splits; it needs no dataset files.
"""

import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_datasets as prep

SQUARE = [(10, 10), (50, 10), (50, 50), (10, 50)]
FAR_SQUARE = [(70, 70), (95, 70), (95, 95), (70, 95)]


# ------------------------------------------------------------------ split
def make_groups() -> tuple[list[list[str]], dict[str, set[str]]]:
    groups = [[f"g{g}_{k}" for k in range(1 + g % 5)] for g in range(200)]
    labels = {n: {"common"} | ({"rare"} if i % 7 == 0 else set())
              for i, n in enumerate(n for g in groups for n in g)}  # fmt: skip
    return groups, labels


def test_groups_are_never_divided_and_shares_are_met() -> None:
    groups, labels = make_groups()
    split = prep.assign_groups(groups, labels, set(), seed=1)
    assert all(len({split[n] for n in g}) == 1 for g in groups)
    assert Counter(split.values()) == {"train": 480, "val": 60, "test": 60}
    rare = Counter(split[n] for n in split if "rare" in labels[n])
    assert abs(rare["val"] - 8.6) <= 2
    assert abs(rare["test"] - 8.6) <= 2


def test_split_is_repeatable_and_ignores_input_order() -> None:
    groups, labels = make_groups()
    first = prep.assign_groups(groups, labels, set(), seed=1)
    assert first == prep.assign_groups(groups[::-1], labels, set(), seed=1)
    assert first != prep.assign_groups(groups, labels, set(), seed=2)


def test_photos_of_unknown_vehicles_only_go_to_train() -> None:
    groups, labels = make_groups()
    unknown = {g[0] for g in groups[::4]}
    split = prep.assign_groups(groups, labels, unknown, seed=1)
    assert {split[n] for g in groups[::4] for n in g} == {"train"}


def test_seconds_to_nearest() -> None:
    times = [100.0, 200.0]
    assert [prep.seconds_to_nearest(t, times) for t in (90, 149, 160, 260)] == [10, 49, 40, 60]
    assert prep.seconds_to_nearest(5, []) == float("inf")


# ------------------------------------------------------------------ labels
def test_label_is_scaled_and_kept_inside_the_image() -> None:
    line = prep.label_line(3, [[(-1, 0), (100, 0), (101, 50)]], 100, 50)
    assert line == "3 0.000000 0.000000 1.000000 0.000000 1.000000 1.000000"


def test_separate_pieces_become_one_outline_with_the_same_area() -> None:
    line = prep.label_line(0, [SQUARE, FAR_SQUARE], 100, 100)
    points = [(x * 100, y * 100) for x, y in prep.parse_label(line)[1]]
    joined = prep.raster([points], (100, 100))
    assert prep.mask_iou(joined, prep.raster([SQUARE, FAR_SQUARE], (100, 100))) > 0.98


def test_pixel_count_of_a_drawn_mask() -> None:
    assert prep.pixel_count(prep.raster([SQUARE], (100, 100))) == 41 * 41


def test_mask_iou_detects_a_shifted_mask() -> None:
    moved = [(x + 20, y) for x, y in SQUARE]
    size = (100, 100)
    assert prep.mask_iou(prep.raster([SQUARE], size), prep.raster([moved], size)) < 0.4


def test_tiny_and_broken_polygons_are_dropped() -> None:
    image = {"objects": [
        {"label": "a", "polygons": [SQUARE, [(1, 1), (2, 1), (2, 2)]]},
        {"label": "b", "polygons": [[(1, 1), (2, 2)]]},
    ]}  # fmt: skip
    assert prep.clean_objects(image) == [{"label": "a", "polygons": [SQUARE]}]


# ------------------------------------------------------------------ images
def jpeg(size: tuple[int, int]) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (250, 250, 0)).save(out, "JPEG", quality=95)
    return out.getvalue()


def test_caption_is_covered_and_large_photo_reduced() -> None:
    name = "train_images/06012020_140224image1.jpg"
    data, width, height = prep.convert_image(jpeg((2016, 1512)), name, cover=True)
    assert (width, height) == (2016, 1512)
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (1024, 768)
        assert all(abs(v - 114) < 6 for v in im.getpixel((100, 20)))
        assert im.getpixel((600, 500))[2] < 30


def test_upright_photos_get_the_caption_size_of_their_camera() -> None:
    name = "train_images/06012020_140224image1.jpg"
    large = [(2016, 1512), (1512, 2016), (1224, 1632), (480, 640)]
    small = [(800, 600), (600, 800), (1066, 600), (600, 1066)]
    assert {prep.caption_box(name, *s) for s in large} == {(0, 0, 380, 96)}
    assert {prep.caption_box(name, *s) for s in small} == {(0, 0, 230, 48)}


def test_small_photo_is_not_enlarged_and_parts_photo_not_covered() -> None:
    data, *_ = prep.convert_image(jpeg((400, 300)), "Car damages dataset/x.png", cover=False)
    with Image.open(io.BytesIO(data)) as im:
        assert im.size == (400, 300)
        assert im.getpixel((5, 5))[2] < 30


def test_converted_names_stay_different_for_both_folders() -> None:
    assert prep.safe_stem("train_images/a_(10).jpg") == "train_a_10"
    assert prep.safe_stem("val_images/a_(10).jpg") == "val_a_10"


# ------------------------------------------------------------------ frozen manifests
@pytest.mark.parametrize(
    ("name", "total", "classes"), [("car_parts", 998, 21), ("vehide", 13622, 7)]
)
def test_frozen_manifest(name: str, total: int, classes: int) -> None:
    rows = prep.read_manifest(name)
    split_of = defaultdict(set)
    for r in rows:
        split_of[r["group"]].add(r["split"])
        split_of[r["md5"]].add(r["split"])
    assert all(len(s) == 1 for s in split_of.values())

    counts = Counter(r["split"] for r in rows)
    assert set(counts) == set(prep.SHARES)
    assert all(abs(counts[s] / len(rows) - v) < 0.01 for s, v in prep.SHARES.items())

    left_out = (prep.SPLIT_DIR / f"{name}_exclusions.csv").read_text("utf-8").splitlines()[1:]
    assert len({r["image"] for r in rows}) == len(rows) == total - len(left_out)
    names = json.loads((prep.SPLIT_DIR / f"{name}_classes.json").read_text("utf-8"))
    assert list(names) == [str(k) for k in range(classes)]
    assert len(set(names.values())) == classes
