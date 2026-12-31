"""Boolean masks and their stored form, the compressed COCO run-length encoding."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from app.schemas.ai import RleMask
from app.schemas.rle import decode_runs

Mask = NDArray[np.bool_]


def check_masks(masks: list[Mask]) -> None:
    """All masks of one image must be two-dimensional, boolean and of the same size."""
    for mask in masks:
        if mask.ndim != 2 or mask.dtype != np.bool_:
            raise ValueError("a mask must be a two-dimensional boolean array")
        if mask.shape != masks[0].shape:
            raise ValueError("all masks must have the size of the original image")


def area(mask: Mask) -> int:
    return int(np.count_nonzero(mask))


def bounding_box(mask: Mask) -> tuple[int, int, int, int]:
    """Smallest (x, y, width, height) around the mask; all zero for an empty mask."""
    rows = np.flatnonzero(mask.any(axis=1))
    columns = np.flatnonzero(mask.any(axis=0))
    if rows.size == 0:
        return (0, 0, 0, 0)
    x, y = int(columns[0]), int(rows[0])
    return (x, y, int(columns[-1]) - x + 1, int(rows[-1]) - y + 1)


def encode(mask: Mask) -> RleMask:
    check_masks([mask])
    if mask.size == 0:
        raise ValueError("a mask needs at least one pixel")
    pixels = mask.ravel(order="F")
    changes = np.flatnonzero(pixels[1:] != pixels[:-1]) + 1
    edges = np.concatenate(([0], changes, [pixels.size]))
    runs = [int(n) for n in np.diff(edges)]
    if pixels[0]:
        runs.insert(0, 0)  # the first run always counts background

    text = []
    for i, run in enumerate(runs):
        value = run - runs[i - 2] if i > 2 else run
        more = True
        while more:
            chunk = value & 0x1F
            value >>= 5
            more = value != (-1 if chunk & 0x10 else 0)
            text.append(chr((chunk | 0x20 if more else chunk) + 48))
    height, width = mask.shape
    return RleMask(size=(height, width), counts="".join(text))


def decode(rle: RleMask) -> Mask:
    height, width = rle.size
    runs = decode_runs(rle.counts, height * width)
    flags = np.arange(len(runs)) % 2 == 1
    return np.repeat(flags, runs).reshape((height, width), order="F")
