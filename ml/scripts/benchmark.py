"""Time and memory of one segmentation model on this computer.

    python ml/scripts/benchmark.py RUNS/car_parts/NAME/weights/best.pt [--imgsz 640] [--photos DIR]
    python ml/scripts/benchmark.py yolo26s-seg.yaml          untrained, shows the hardware limit

Prints JSON. Without ``--photos`` a generated picture is used; an untrained model finds nothing, so
the time for drawing masks is then missing. Loading and the first two calls are not part of the
time per photo.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from pathlib import Path


def peak_ram_mb() -> float:
    import psutil

    info = psutil.Process().memory_info()
    peak = getattr(info, "peak_wset", None)  # Windows only
    if peak is None:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    return round(peak / 1e6)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", help="weights (.pt) or an architecture file (.yaml)")
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--photos", type=Path, help="folder with photos")
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()

    import numpy as np
    import torch
    from ultralytics import YOLO

    if args.photos:
        pictures: list = [str(p) for p in sorted(args.photos.iterdir())[: args.runs]]
    else:
        noise = np.random.default_rng(0).integers(0, 255, (768, 1024, 3), dtype=np.uint8)
        pictures = [noise] * args.runs

    started = time.perf_counter()
    model = YOLO(args.model, task="segment")
    for _ in range(2):
        model.predict(pictures[0], imgsz=args.imgsz, retina_masks=True, verbose=False)
    ready = time.perf_counter() - started

    times = []
    for picture in pictures:
        t = time.perf_counter()
        model.predict(picture, imgsz=args.imgsz, retina_masks=True, verbose=False)
        times.append((time.perf_counter() - t) * 1000)

    gpu = torch.cuda.is_available()
    result = {
        "model": Path(args.model).name,
        "trained_weights": args.model.endswith(".pt"),
        "input": "photos" if args.photos else "generated picture 1024x768",
        "imgsz": args.imgsz,
        "device": torch.cuda.get_device_name(0) if gpu else platform.processor(),
        "photos": len(times),
        "ready_after_s": round(ready, 1),
        "median_ms": round(statistics.median(times)),
        "slowest_ms": round(max(times)),
        "peak_ram_mb": peak_ram_mb(),
        "peak_gpu_memory_mb": round(torch.cuda.max_memory_allocated() / 1e6) if gpu else None,
    }
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
