"""Stages 1 and 2: the interface of a segmentation model and its Ultralytics adapter.

PyTorch and Ultralytics (``pip install -e .[inference]``) are imported only when a model is
loaded. A ``.pt`` file can run code when it is opened, so only files registered by the operator
are loaded, after their hash was checked.
"""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray

from app.pipeline.masks import Mask

Pixels = NDArray[np.uint8]  # height x width x 3, RGB


@dataclass(frozen=True, slots=True)
class Segment:
    class_index: int
    confidence: float
    mask: Mask  # at the size of the image


@dataclass(frozen=True, slots=True)
class SegmenterSpec:
    path: Path
    image_size: int
    score_threshold: float


class Segmenter(Protocol):
    class_map: dict[int, str]
    runtime: dict[str, str]

    def predict(self, pixels: Pixels) -> list[Segment]:
        """All instances found. An empty list is a valid result; a failure raises."""
        ...


class SegmenterLoader(Protocol):
    def __call__(self, spec: SegmenterSpec) -> Segmenter: ...


class YoloSegmenter:
    def __init__(self, spec: SegmenterSpec) -> None:
        os.environ["YOLO_OFFLINE"] = "true"  # no usage reports or downloads while analysing
        import torch
        import ultralytics

        self._torch: Any = torch
        self._spec = spec
        self._device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self._model: Any = ultralytics.YOLO(str(spec.path), task="segment")
        self.class_map = {int(k): str(v) for k, v in self._model.names.items()}
        self.runtime = {
            "python": platform.python_version(),
            "torch": str(torch.__version__),
            "ultralytics": str(ultralytics.__version__),
            "device": self._device,
        }
        self.predict(np.zeros((spec.image_size, spec.image_size, 3), dtype=np.uint8))

    def predict(self, pixels: Pixels) -> list[Segment]:
        from ultralytics.utils.ops import scale_masks

        height, width = pixels.shape[:2]
        [found] = self._model.predict(
            np.ascontiguousarray(pixels[..., ::-1]),  # Ultralytics expects BGR
            imgsz=self._spec.image_size,
            conf=self._spec.score_threshold,
            device=self._device,
            retina_masks=False,  # masks at the model's input size, as in validation
            verbose=False,
        )
        if found.masks is None:
            return []
        segments = []
        # One mask at a time: full-size masks of a large photo do not fit in memory together
        # with the floating-point copies used for scaling.
        for box, small in zip(found.boxes, found.masks.data, strict=True):
            with self._torch.inference_mode():
                scaled = scale_masks(small[None, None].float(), (height, width))[0, 0] > 0.5
            segments.append(
                Segment(int(box.cls.item()), float(box.conf.item()), scaled.cpu().numpy())
            )
        return segments
