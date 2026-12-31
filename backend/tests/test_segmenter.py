"""The real Ultralytics adapter with untrained weights: sizes and types, not quality.

Runs only where the inference packages are installed.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.pipeline.segmenter import SegmenterSpec, YoloSegmenter

pytest.importorskip("ultralytics")


@pytest.fixture(scope="module")
def weights(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from ultralytics import YOLO

    path = tmp_path_factory.mktemp("weights") / "untrained.pt"
    YOLO("yolo26n-seg.yaml", task="segment").save(str(path))
    return path


@pytest.mark.parametrize("size", [(300, 500), (900, 400), (320, 320)])
def test_masks_have_the_size_of_the_photo(weights: Path, size: tuple[int, int]) -> None:
    model = YoloSegmenter(SegmenterSpec(weights, 320, 1e-6))
    noise = np.random.default_rng(0).integers(0, 255, (*size, 3), dtype=np.uint8)
    found = model.predict(noise)
    assert found, "an untrained model with almost no score limit returns some instances"
    for segment in found:
        assert segment.mask.shape == size and segment.mask.dtype == np.bool_
        assert 0 <= segment.confidence <= 1
        assert segment.class_index in model.class_map


def test_high_score_limit_gives_an_empty_result(weights: Path) -> None:
    model = YoloSegmenter(SegmenterSpec(weights, 320, 0.99))
    assert model.predict(np.zeros((300, 500, 3), dtype=np.uint8)) == []
