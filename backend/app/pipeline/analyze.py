"""Stages 1 to 5 for one image. No database access."""

from __future__ import annotations

from time import perf_counter

from app.models.enums import AssociationStatus, CostStatus, ImageAnalysisStatus
from app.pipeline.association import AssociationConfig, associate
from app.pipeline.masks import area, bounding_box, encode
from app.pipeline.segmenter import Pixels, Segment, Segmenter
from app.pipeline.severity import SeverityConfig, assess
from app.schemas.ai import (
    Association,
    CostResult,
    DamageInstance,
    Finding,
    ImageAnalysisResult,
    ImageInputMetadata,
    PartInstance,
)

NO_COST = CostResult(status=CostStatus.MODEL_UNAVAILABLE, reason="no_active_cost_model")


def analyze_image(
    image: ImageInputMetadata,
    pixels: Pixels,
    part_model: Segmenter,
    damage_model: Segmenter,
    association_config: AssociationConfig | None,
    severity_config: SeverityConfig | None,
) -> ImageAnalysisResult:
    if pixels.shape != (image.height, image.width, 3):
        raise ValueError("the decoded image does not have the recorded size")

    started = perf_counter()
    parts = part_model.predict(pixels)
    parts_done = perf_counter()
    damages = damage_model.predict(pixels)
    damages_done = perf_counter()

    labels = [part_model.class_map[p.class_index] for p in parts]
    part_masks = [p.mask for p in parts]
    if association_config is None:
        links = [
            Association(
                damage_ref=ref,
                status=AssociationStatus.UNASSIGNED,
                reason="association_not_calibrated",
            )
            for ref in range(len(damages))
        ]
    else:
        links = associate(
            [d.mask for d in damages],
            list(zip(labels, part_masks, strict=True)),
            association_config,
        )

    findings = []
    for damage, link in zip(damages, links, strict=True):
        instance = DamageInstance.model_validate(_measure(damage, damage_model))
        severity = assess(link, instance.class_label, part_masks, severity_config)
        findings.append(Finding(damage=instance, association=link, severity=severity, cost=NO_COST))
    return ImageAnalysisResult(
        image=image,
        status=ImageAnalysisStatus.PROCESSED,
        parts=[PartInstance.model_validate(_measure(p, part_model)) for p in parts],
        findings=findings,
        timings_ms={
            "parts": round((parts_done - started) * 1000, 1),
            "damages": round((damages_done - parts_done) * 1000, 1),
            "measurements": round((perf_counter() - damages_done) * 1000, 1),
        },
    )


def _measure(segment: Segment, model: Segmenter) -> dict[str, object]:
    return {
        "class_index": segment.class_index,
        "class_label": model.class_map[segment.class_index],
        "confidence": segment.confidence,
        "mask": encode(segment.mask),
        "bbox_xywh": bounding_box(segment.mask),
        "area_px": area(segment.mask),
    }
