"""Run lengths of the compressed COCO mask encoding, without NumPy (also used by the API)."""

from __future__ import annotations


def decode_runs(counts: str, pixels: int) -> list[int]:
    """Alternating background and mask runs, column by column. They must cover ``pixels``."""
    runs: list[int] = []
    value = shift = 0
    for char in counts:
        chunk = ord(char) - 48
        if not 0 <= chunk < 64:
            raise ValueError("invalid character in the mask encoding")
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk & 0x20:
            continue
        if chunk & 0x10:
            value -= 1 << shift
        runs.append(value + runs[-2] if len(runs) > 2 else value)
        value = shift = 0
    if shift or min(runs, default=-1) < 0 or sum(runs) != pixels:
        raise ValueError("the mask encoding does not match its size")
    return runs
