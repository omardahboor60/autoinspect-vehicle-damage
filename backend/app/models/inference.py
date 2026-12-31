"""Inference runs and their per-image results (pipeline stages 1-5).

These tables are empty until a real, registered model produces output. Nothing in the
application writes simulated predictions into them.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum
from app.db.types import JSONDocument, MoneyDecimal, UTCDateTime
from app.models.enums import (
    AssociationStatus,
    CostStatus,
    ImageAnalysisStatus,
    InferenceRunStatus,
    SeverityCategory,
    SeverityStatus,
)

if TYPE_CHECKING:
    from app.models.inspection import Inspection, InspectionImage


def _model_version_fk() -> Mapped[uuid.UUID | None]:
    # RESTRICT: a model version referenced by a run can be retired, never deleted.
    return mapped_column(Uuid(), ForeignKey("model_versions.id", ondelete="RESTRICT"))


class InferenceRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One execution of the pipeline over an inspection. Also the worker's job-queue row."""

    __tablename__ = "inference_runs"
    __table_args__ = (
        CheckConstraint("attempt >= 0", name="attempt_non_negative"),
        Index("ix_inference_runs_status_created_at", "status", "created_at"),
        Index("ix_inference_runs_inspection_id_created_at", "inspection_id", "created_at"),
    )

    inspection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False
    )
    triggered_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(), ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[InferenceRunStatus] = mapped_column(
        str_enum(InferenceRunStatus, "inference_run_status"),
        default=InferenceRunStatus.QUEUED,
        nullable=False,
    )
    part_model_version_id: Mapped[uuid.UUID | None] = _model_version_fk()
    damage_model_version_id: Mapped[uuid.UUID | None] = _model_version_fk()
    association_config_version_id: Mapped[uuid.UUID | None] = _model_version_fk()
    # NULL means severity is uncalibrated or unavailable for this run.
    severity_config_version_id: Mapped[uuid.UUID | None] = _model_version_fk()
    # NULL means no cost model was active.
    cost_model_version_id: Mapped[uuid.UUID | None] = _model_version_fk()
    pipeline_code_version: Mapped[str | None] = mapped_column(String(80))
    runtime_env: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    run_config: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    attempt: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    claimed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_detail: Mapped[str | None] = mapped_column(Text)

    inspection: Mapped[Inspection] = relationship(back_populates="inference_runs")
    image_analyses: Mapped[list[ImageAnalysis]] = relationship(
        back_populates="inference_run", cascade="all, delete-orphan", passive_deletes=True
    )


class ImageAnalysis(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Processing of one image within one run."""

    __tablename__ = "image_analyses"
    __table_args__ = (
        UniqueConstraint("inference_run_id", "image_id"),
        CheckConstraint("length(image_sha256) = 64", name="image_sha256_length"),
        CheckConstraint(
            "status <> 'failed' OR error_code IS NOT NULL", name="failed_has_error_code"
        ),
    )

    inference_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inference_runs.id", ondelete="CASCADE"), nullable=False
    )
    image_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inspection_images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[ImageAnalysisStatus] = mapped_column(
        str_enum(ImageAnalysisStatus, "image_analysis_status"),
        default=ImageAnalysisStatus.PENDING,
        nullable=False,
    )
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_detail: Mapped[str | None] = mapped_column(Text)
    timings_ms: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    # Hash of the exact pixels analysed (guards against the image changing later).
    image_sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    inference_run: Mapped[InferenceRun] = relationship(back_populates="image_analyses")
    image: Mapped[InspectionImage] = relationship()
    part_segments: Mapped[list[PartSegment]] = relationship(
        back_populates="image_analysis", cascade="all, delete-orphan", passive_deletes=True
    )
    damage_detections: Mapped[list[DamageDetection]] = relationship(
        back_populates="image_analysis", cascade="all, delete-orphan", passive_deletes=True
    )


class _SegmentColumns:
    """Shared columns for model-predicted instances (stages 1 and 2)."""

    image_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("image_analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_index: Mapped[int] = mapped_column(nullable=False)
    class_label: Mapped[str] = mapped_column(String(80), nullable=False)
    # Model score in [0, 1]; not a calibrated probability unless a study shows otherwise.
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # COCO RLE {"size": [h, w], "counts": "..."} at canonical image resolution.
    mask_rle: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False)
    # [x, y, w, h] in pixels.
    bbox: Mapped[list[int]] = mapped_column(JSONDocument, nullable=False)
    area_px: Mapped[int] = mapped_column(nullable=False)


def _segment_checks() -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        CheckConstraint("area_px >= 0", name="area_non_negative"),
        CheckConstraint("class_index >= 0", name="class_index_non_negative"),
    )


class PartSegment(UUIDPrimaryKeyMixin, _SegmentColumns, Base):
    """Stage 1 output: one predicted vehicle-part instance."""

    __tablename__ = "part_segments"
    __table_args__ = _segment_checks()

    image_analysis: Mapped[ImageAnalysis] = relationship(back_populates="part_segments")


class DamageDetection(UUIDPrimaryKeyMixin, _SegmentColumns, Base):
    """Stage 2 output: one predicted damage instance."""

    __tablename__ = "damage_detections"
    __table_args__ = _segment_checks()

    image_analysis: Mapped[ImageAnalysis] = relationship(back_populates="damage_detections")
    association: Mapped[DamagePartAssociation | None] = relationship(
        back_populates="damage_detection", cascade="all, delete-orphan", passive_deletes=True
    )


class DamagePartAssociation(UUIDPrimaryKeyMixin, Base):
    """Stage 3: never forces an assignment; ambiguous and unassigned are explicit."""

    __tablename__ = "damage_part_associations"
    __table_args__ = (
        CheckConstraint(
            "(status = 'assigned') = (part_segment_id IS NOT NULL)",
            name="part_iff_assigned",
        ),
        CheckConstraint(
            "damage_coverage IS NULL OR (damage_coverage >= 0 AND damage_coverage <= 1)",
            name="coverage_range",
        ),
        CheckConstraint(
            "intersection_px IS NULL OR intersection_px >= 0", name="intersection_non_negative"
        ),
    )

    damage_detection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("damage_detections.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    part_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(), ForeignKey("part_segments.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[AssociationStatus] = mapped_column(
        str_enum(AssociationStatus, "association_status"), nullable=False
    )
    intersection_px: Mapped[int | None] = mapped_column()
    # |D âˆ© P| / |D|: share of the damage that lies inside the part.
    damage_coverage: Mapped[float | None] = mapped_column(Float)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDocument, default=list, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(80))

    damage_detection: Mapped[DamageDetection] = relationship(back_populates="association")
    part_segment: Mapped[PartSegment | None] = relationship()
    severity_assessment: Mapped[SeverityAssessment | None] = relationship(
        back_populates="association", cascade="all, delete-orphan", passive_deletes=True
    )


class SeverityAssessment(UUIDPrimaryKeyMixin, Base):
    """Stage 4. ``severity`` stays NULL until a severity configuration is active."""

    __tablename__ = "severity_assessments"
    __table_args__ = (
        CheckConstraint(
            "(status = 'assessed') = (severity IS NOT NULL)", name="severity_iff_assessed"
        ),
        CheckConstraint(
            # A category from the damage type needs no part, so it can come without a ratio.
            "status <> 'uncalibrated' OR damage_ratio IS NOT NULL",
            name="ratio_required_when_uncalibrated",
        ),
        CheckConstraint(
            "damage_ratio IS NULL OR (damage_ratio >= 0 AND damage_ratio <= 1)",
            name="damage_ratio_range",
        ),
    )

    association_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(),
        ForeignKey("damage_part_associations.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    # Area(Damage âˆ© Part) / Area(Part)
    damage_ratio: Mapped[float | None] = mapped_column(Float)
    severity: Mapped[SeverityCategory | None] = mapped_column(
        str_enum(SeverityCategory, "severity_category")
    )
    status: Mapped[SeverityStatus] = mapped_column(
        str_enum(SeverityStatus, "severity_status"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(80))

    association: Mapped[DamagePartAssociation] = relationship(back_populates="severity_assessment")
    cost_estimate: Mapped[RepairCostEstimate | None] = relationship(
        back_populates="severity_assessment", cascade="all, delete-orphan", passive_deletes=True
    )


class RepairCostEstimate(UUIDPrimaryKeyMixin, Base):
    """Stage 5. A number exists only when a trained cost model produced it."""

    __tablename__ = "repair_cost_estimates"
    __table_args__ = (
        CheckConstraint(
            "(status = 'estimated') = (point_estimate IS NOT NULL)",
            name="estimate_iff_estimated",
        ),
        CheckConstraint(
            "point_estimate IS NULL OR currency IS NOT NULL", name="currency_with_estimate"
        ),
        CheckConstraint(
            "(interval_low IS NULL) = (interval_high IS NULL)", name="interval_both_or_neither"
        ),
        CheckConstraint(
            "interval_low IS NULL OR status = 'estimated'", name="interval_only_when_estimated"
        ),
        CheckConstraint("currency IS NULL OR length(currency) = 3", name="currency_iso4217"),
    )

    severity_assessment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(),
        ForeignKey("severity_assessments.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    status: Mapped[CostStatus] = mapped_column(str_enum(CostStatus, "cost_status"), nullable=False)
    # The exact feature vector given to the model (audit and reproducibility).
    features: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    currency: Mapped[str | None] = mapped_column(String(3))
    point_estimate: Mapped[Decimal | None] = mapped_column(MoneyDecimal(12, 2))
    interval_low: Mapped[Decimal | None] = mapped_column(MoneyDecimal(12, 2))
    interval_high: Mapped[Decimal | None] = mapped_column(MoneyDecimal(12, 2))
    reason: Mapped[str | None] = mapped_column(String(80))

    severity_assessment: Mapped[SeverityAssessment] = relationship(back_populates="cost_estimate")
