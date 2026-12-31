"""Typed AI pipeline contracts (torch-free).

These Pydantic models define what a future inference worker must produce and what the API
will serve. They encode the project's honesty rules as validation:

* no severity category without an active severity configuration;
* no cost figure without a trained cost model;
* no part reference unless the association is ``assigned``;
* unprocessed or failed images carry no predictions.

No thresholds, calibration values or prices are defined anywhere in this module.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import (
    AssociationStatus,
    CostStatus,
    ImageAnalysisStatus,
    InferenceRunStatus,
    ModelTask,
    SeverityCategory,
    SeverityStatus,
    ViewAngle,
)

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Fraction = Annotated[float, Field(ge=0.0, le=1.0)]
NonNegativeInt = Annotated[int, Field(ge=0)]
ReasonCode = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,79}$")]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- inputs
class ImageInputMetadata(_Contract):
    """What the worker receives about a canonical (sanitised, oriented) image."""

    image_id: uuid.UUID
    width: Annotated[int, Field(gt=0)]
    height: Annotated[int, Field(gt=0)]
    sha256: Sha256
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    declared_view: ViewAngle | None = None


# --------------------------------------------------------------------------- model registry
class ModelVersionInfo(_Contract):
    task: ModelTask
    name: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    version: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    framework: str | None = None
    artifact_sha256: Sha256 | None = None
    class_map: dict[int, str] | None = None
    metrics_source: str | None = Field(
        default=None, description="URI of the generated evaluation report the metrics came from."
    )


# --------------------------------------------------------------------------- stages 1-2
class RleMask(_Contract):
    """COCO run-length encoding at canonical image resolution (column-major counts)."""

    encoding: Literal["coco_rle"] = "coco_rle"
    size: tuple[Annotated[int, Field(gt=0)], Annotated[int, Field(gt=0)]]  # (height, width)
    counts: Annotated[str, StringConstraints(min_length=1)]


class Instance(_Contract):
    class_index: NonNegativeInt
    class_label: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    confidence: Fraction = Field(
        description="Model score in [0, 1]. Not a calibrated probability unless validated."
    )
    mask: RleMask
    bbox_xywh: tuple[NonNegativeInt, NonNegativeInt, NonNegativeInt, NonNegativeInt]
    area_px: NonNegativeInt = Field(description="Pixel count of the decoded mask.")

    @model_validator(mode="after")
    def _area_within_image(self) -> Self:
        h, w = self.mask.size
        if self.area_px > h * w:
            raise ValueError("area_px cannot exceed the mask's pixel count")
        x, y, bw, bh = self.bbox_xywh
        if x + bw > w or y + bh > h:
            raise ValueError("bbox lies outside the mask frame")
        return self


class PartInstance(Instance):
    """Stage 1: vehicle-part segmentation output."""


class DamageInstance(Instance):
    """Stage 2: damage detection and segmentation output."""


# --------------------------------------------------------------------------- stage 3
class AssociationCandidate(_Contract):
    part_ref: NonNegativeInt
    part_label: str
    intersection_px: Annotated[int, Field(gt=0)]
    damage_coverage: Fraction


class Association(_Contract):
    damage_ref: NonNegativeInt
    status: AssociationStatus
    part_ref: NonNegativeInt | None = None
    intersection_px: NonNegativeInt | None = None
    damage_coverage: Fraction | None = Field(default=None, description="|D ∩ P| / |D|")
    candidates: list[AssociationCandidate] = Field(default_factory=list)
    reason: ReasonCode | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        assigned = self.status is AssociationStatus.ASSIGNED
        if assigned != (self.part_ref is not None):
            raise ValueError("part_ref must be set if and only if status is 'assigned'")
        if assigned and (self.intersection_px is None or self.damage_coverage is None):
            raise ValueError("an assigned association requires intersection_px and coverage")
        if not assigned and self.reason is None:
            raise ValueError("ambiguous or unassigned associations require a reason")
        return self


# --------------------------------------------------------------------------- stage 4
def damage_ratio(intersection_px: int, part_area_px: int) -> float | None:
    """Damage Ratio = Area(Damage ∩ Part) / Area(Part). ``None`` for a degenerate part mask."""
    if intersection_px < 0 or part_area_px < 0:
        raise ValueError("pixel counts cannot be negative")
    if part_area_px == 0:
        return None
    if intersection_px > part_area_px:
        raise ValueError("intersection cannot exceed the part area")
    return intersection_px / part_area_px


class SeverityResult(_Contract):
    status: SeverityStatus
    damage_ratio: Fraction | None = Field(default=None, description="|D ∩ P| / |P|")
    severity: SeverityCategory | None = None
    severity_config_version_id: uuid.UUID | None = None
    reason: ReasonCode | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is SeverityStatus.ASSESSED:
            if self.severity is None:
                raise ValueError("an assessed severity needs a category")
            if self.severity_config_version_id is None:
                raise ValueError("a severity category requires an active severity_config version")
        elif self.severity is not None:
            raise ValueError("severity must be null unless status is 'assessed'")
        if self.status is SeverityStatus.UNCALIBRATED and self.damage_ratio is None:
            raise ValueError("an uncalibrated assessment still reports the measured damage ratio")
        if self.status is SeverityStatus.NOT_ASSESSABLE:
            if self.damage_ratio is not None:
                raise ValueError("not_assessable results carry no damage ratio")
            if self.reason is None:
                raise ValueError("not_assessable results require a reason")
        return self


# --------------------------------------------------------------------------- stage 5
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]


class CostResult(_Contract):
    status: CostStatus
    features: dict[str, str | float | int | bool | None] | None = None
    currency: CurrencyCode | None = None
    point_estimate: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)] | None = None
    interval: tuple[Decimal, Decimal] | None = None
    cost_model_version_id: uuid.UUID | None = None
    reason: ReasonCode | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        estimated = self.status is CostStatus.ESTIMATED
        if estimated:
            if self.point_estimate is None or self.currency is None:
                raise ValueError("an estimate needs a point_estimate and a currency")
            if self.cost_model_version_id is None or self.features is None:
                raise ValueError("an estimate must reference its cost model and exact features")
        else:
            if self.point_estimate is not None or self.interval is not None:
                raise ValueError("no amount may be present unless status is 'estimated'")
            if self.reason is None:
                raise ValueError("model_unavailable / not_estimable results require a reason")
        if self.interval is not None:
            low, high = self.interval
            if low > high:
                raise ValueError("interval lower bound exceeds upper bound")
        return self


# --------------------------------------------------------------------------- per image / run
class Finding(_Contract):
    """One damage instance with its downstream stage outcomes."""

    damage: DamageInstance
    association: Association
    severity: SeverityResult
    cost: CostResult


class ImageAnalysisResult(_Contract):
    image: ImageInputMetadata
    status: ImageAnalysisStatus
    parts: list[PartInstance] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    error_code: ReasonCode | None = None
    timings_ms: dict[str, Annotated[float, Field(ge=0)]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is not ImageAnalysisStatus.PROCESSED and (self.parts or self.findings):
            raise ValueError("only processed images may carry predictions")
        if self.status is ImageAnalysisStatus.FAILED and self.error_code is None:
            raise ValueError("failed analyses require an error_code")
        h_w = (self.image.height, self.image.width)
        for inst in [*self.parts, *(f.damage for f in self.findings)]:
            if inst.mask.size != h_w:
                raise ValueError("masks must be at canonical image resolution")
        for idx, finding in enumerate(self.findings):
            assoc = finding.association
            if assoc.damage_ref != idx:
                raise ValueError("association.damage_ref must reference its own finding")
            refs = [c.part_ref for c in assoc.candidates]
            if assoc.part_ref is not None:
                refs.append(assoc.part_ref)
            if any(ref >= len(self.parts) for ref in refs):
                raise ValueError("association references a part outside this image")
        return self


class StageStatus(StrEnum):
    AVAILABLE = "available"
    MODEL_UNAVAILABLE = "model_unavailable"
    NOT_CALIBRATED = "not_calibrated"
    NOT_IMPLEMENTED = "not_implemented"


class PipelineStage(_Contract):
    key: Literal[
        "part_segmentation",
        "damage_segmentation",
        "association",
        "severity",
        "repair_cost",
        "report",
    ]
    label: str
    status: StageStatus
    model_version: ModelVersionInfo | None = None
    detail: str

    @model_validator(mode="after")
    def _version_iff_available(self) -> Self:
        if self.key == "report":  # written by the application, not by a model
            return self
        if (self.status is StageStatus.AVAILABLE) != (self.model_version is not None):
            raise ValueError("a stage is available exactly when an active version backs it")
        return self


class InferenceRunSummary(_Contract):
    id: uuid.UUID
    inspection_id: uuid.UUID
    status: InferenceRunStatus
    created_at: datetime
    finished_at: datetime | None = None
    error_code: ReasonCode | None = None


class AnalysisResults(_Contract):
    """Latest run of an inspection. Findings are per image: no cross-image totals (U17)."""

    run: InferenceRunSummary | None
    score_thresholds: dict[str, float] = Field(default_factory=dict)
    model_versions: list[ModelVersionInfo] = Field(default_factory=list)
    images: list[ImageAnalysisResult] = Field(default_factory=list)


class ReportImageSection(_Contract):
    image_id: uuid.UUID
    image_sha256: Sha256
    filename: str
    analysis_status: ImageAnalysisStatus
    error_code: ReasonCode | None = None
    parts: list[PartInstance] = Field(default_factory=list)  # empty in reports of template 1
    findings: list[Finding] = Field(default_factory=list)


class ReportSnapshot(_Contract):
    """Immutable report content. Findings are per image: no cross-image totals (U17)."""

    inspection_id: uuid.UUID
    inspection_title: str
    inspection_created_at: datetime
    vehicle: str | None = None
    notes: str | None = None
    inference_run_id: uuid.UUID
    template_version: str
    generated_at: datetime
    images: list[ReportImageSection]
    score_thresholds: dict[str, float] = Field(default_factory=dict)
    model_versions: list[ModelVersionInfo]
    disclaimers: list[str] = Field(min_length=1)
