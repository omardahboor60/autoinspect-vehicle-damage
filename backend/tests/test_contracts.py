"""AI contract validation: optional fields, unavailable/incomplete states, honesty rules.

The instances below are hand-written validation fixtures, not model output; they exist
only to show which states the contracts accept and reject.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import Session

from app.db.types import MoneyDecimal
from app.models import ModelVersion
from app.models.enums import (
    AssociationStatus,
    CostStatus,
    ImageAnalysisStatus,
    ModelTask,
    ModelVersionStatus,
    SeverityCategory,
    SeverityStatus,
)
from app.schemas.ai import (
    Association,
    CostResult,
    ImageAnalysisResult,
    ImageInputMetadata,
    PartInstance,
    PipelineStage,
    ReportSnapshot,
    SeverityResult,
    StageStatus,
    damage_ratio,
)
from app.services.system_status import build_pipeline_status

IMAGE = ImageInputMetadata(
    image_id=uuid.uuid4(), width=8, height=4, sha256="b" * 64, content_type="image/png"
)


def _instance(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "class_index": 0,
        "class_label": "label_from_class_map",
        "confidence": 0.5,
        "mask": {"size": (4, 8), "counts": "x"},
        "bbox_xywh": (0, 0, 2, 2),
        "area_px": 4,
    }
    base.update(overrides)
    return base


def _part(**overrides: Any) -> PartInstance:
    return PartInstance.model_validate(_instance(**overrides))


# --------------------------------------------------------------------------- damage ratio
def test_damage_ratio_formula() -> None:
    assert damage_ratio(25, 100) == 0.25
    assert damage_ratio(0, 100) == 0.0
    assert damage_ratio(5, 0) is None  # degenerate part mask -> not assessable
    with pytest.raises(ValueError):
        damage_ratio(101, 100)
    with pytest.raises(ValueError):
        damage_ratio(-1, 100)


# --------------------------------------------------------------------------- severity
def test_uncalibrated_severity_reports_ratio_without_category() -> None:
    result = SeverityResult(status=SeverityStatus.UNCALIBRATED, damage_ratio=0.12)
    assert result.severity is None


def test_category_without_calibration_rejected() -> None:
    with pytest.raises(ValidationError):
        SeverityResult(
            status=SeverityStatus.UNCALIBRATED, damage_ratio=0.12, severity=SeverityCategory.MINOR
        )
    with pytest.raises(ValidationError):  # "assessed" still needs a calibrated config version
        SeverityResult(
            status=SeverityStatus.ASSESSED, damage_ratio=0.12, severity=SeverityCategory.MINOR
        )


def test_assessed_severity_requires_config_reference() -> None:
    result = SeverityResult(
        status=SeverityStatus.ASSESSED,
        damage_ratio=0.12,
        severity=SeverityCategory.MINOR,
        severity_config_version_id=uuid.uuid4(),
    )
    assert result.severity is SeverityCategory.MINOR


def test_not_assessable_needs_reason_and_no_ratio() -> None:
    SeverityResult(status=SeverityStatus.NOT_ASSESSABLE, reason="association_unassigned")
    with pytest.raises(ValidationError):
        SeverityResult(status=SeverityStatus.NOT_ASSESSABLE)
    with pytest.raises(ValidationError):
        SeverityResult(status=SeverityStatus.NOT_ASSESSABLE, damage_ratio=0.1, reason="x_y")


def test_ratio_bounds() -> None:
    with pytest.raises(ValidationError):
        SeverityResult(status=SeverityStatus.UNCALIBRATED, damage_ratio=1.5)


# --------------------------------------------------------------------------- cost
def test_model_unavailable_cost_has_no_amount() -> None:
    CostResult(status=CostStatus.MODEL_UNAVAILABLE, reason="no_active_cost_model")
    with pytest.raises(ValidationError):
        CostResult(
            status=CostStatus.MODEL_UNAVAILABLE,
            reason="no_active_cost_model",
            point_estimate=Decimal("100.00"),
        )
    with pytest.raises(ValidationError):
        CostResult(status=CostStatus.NOT_ESTIMABLE)  # reason required


def test_estimate_requires_model_currency_and_features() -> None:
    with pytest.raises(ValidationError):
        CostResult(status=CostStatus.ESTIMATED, point_estimate=Decimal("1.00"), currency="EUR")
    with pytest.raises(ValidationError):
        CostResult(
            status=CostStatus.ESTIMATED,
            point_estimate=Decimal("1.00"),
            currency="eur",
            features={},
            cost_model_version_id=uuid.uuid4(),
        )


def test_interval_order_enforced() -> None:
    with pytest.raises(ValidationError):
        CostResult(
            status=CostStatus.ESTIMATED,
            point_estimate=Decimal("1.00"),
            currency="EUR",
            features={"part_label": "x"},
            cost_model_version_id=uuid.uuid4(),
            interval=(Decimal("5.00"), Decimal("2.00")),
        )


def test_money_type_is_exact_on_sqlite() -> None:
    money = MoneyDecimal(12, 2)
    dialect = sqlite.dialect()
    assert money.process_bind_param(Decimal("1234.5"), dialect) == "1234.50"
    assert money.process_result_value("1234.50", dialect) == Decimal("1234.50")
    with pytest.raises(TypeError):
        money.process_bind_param(1.5, dialect)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- association
def test_association_rules() -> None:
    Association(damage_ref=0, status=AssociationStatus.UNASSIGNED, reason="no_overlap")
    with pytest.raises(ValidationError):
        Association(damage_ref=0, status=AssociationStatus.UNASSIGNED)  # reason required
    with pytest.raises(ValidationError):
        Association(damage_ref=0, status=AssociationStatus.AMBIGUOUS, part_ref=0, reason="m")
    with pytest.raises(ValidationError):
        Association(damage_ref=0, status=AssociationStatus.ASSIGNED, part_ref=0)


# --------------------------------------------------------------------------- image results
@pytest.mark.parametrize("status", [ImageAnalysisStatus.PENDING, ImageAnalysisStatus.FAILED])
def test_unprocessed_images_carry_no_predictions(status: ImageAnalysisStatus) -> None:
    with pytest.raises(ValidationError):
        ImageAnalysisResult(
            image=IMAGE, status=status, parts=[_part()], error_code="model_unavailable"
        )


def test_failed_analysis_requires_error_code() -> None:
    with pytest.raises(ValidationError):
        ImageAnalysisResult(image=IMAGE, status=ImageAnalysisStatus.FAILED)
    ok = ImageAnalysisResult(
        image=IMAGE, status=ImageAnalysisStatus.FAILED, error_code="image_undecodable"
    )
    assert ok.parts == [] and ok.findings == []


def test_empty_processed_result_is_valid() -> None:
    result = ImageAnalysisResult(image=IMAGE, status=ImageAnalysisStatus.PROCESSED)
    assert result.findings == []


def test_mask_must_match_canonical_resolution() -> None:
    with pytest.raises(ValidationError):
        ImageAnalysisResult(
            image=IMAGE,
            status=ImageAnalysisStatus.PROCESSED,
            parts=[_part(mask={"size": (100, 100), "counts": "x"})],
        )


def test_instance_bounds() -> None:
    with pytest.raises(ValidationError):
        ImageAnalysisResult(
            image=IMAGE, status=ImageAnalysisStatus.PROCESSED, parts=[_part(confidence=1.2)]
        )
    with pytest.raises(ValidationError):
        ImageAnalysisResult(
            image=IMAGE, status=ImageAnalysisStatus.PROCESSED, parts=[_part(area_px=999)]
        )


def test_finding_cannot_reference_missing_part() -> None:
    finding = {
        "damage": _instance(),
        "association": {
            "damage_ref": 0,
            "status": "assigned",
            "part_ref": 3,
            "intersection_px": 1,
            "damage_coverage": 0.25,
        },
        "severity": {"status": "uncalibrated", "damage_ratio": 0.25},
        "cost": {"status": "model_unavailable", "reason": "no_active_cost_model"},
    }
    with pytest.raises(ValidationError):
        ImageAnalysisResult.model_validate(
            {"image": IMAGE, "status": "processed", "parts": [_instance()], "findings": [finding]}
        )


def test_report_snapshot_requires_disclaimer_and_has_no_total() -> None:
    assert "total" not in " ".join(ReportSnapshot.model_fields)

    def snapshot(disclaimers: list[str]) -> ReportSnapshot:
        return ReportSnapshot(
            inspection_id=uuid.uuid4(),
            inspection_title="x",
            inspection_created_at=datetime.now(UTC),
            inference_run_id=uuid.uuid4(),
            template_version="1",
            generated_at=datetime.now(UTC),
            images=[],
            model_versions=[],
            disclaimers=disclaimers,
        )

    snapshot(["x"])
    with pytest.raises(ValidationError, match="disclaimers"):
        snapshot([])


# --------------------------------------------------------------------------- pipeline status
def test_stage_available_only_with_model_version() -> None:
    with pytest.raises(ValidationError):
        PipelineStage(key="severity", label="x", status=StageStatus.AVAILABLE, detail="x")


def test_pipeline_without_registry_entries_is_unavailable() -> None:
    stages = build_pipeline_status({})
    assert [s.status for s in stages] == [
        StageStatus.MODEL_UNAVAILABLE,
        StageStatus.MODEL_UNAVAILABLE,
        StageStatus.NOT_CALIBRATED,
        StageStatus.NOT_CALIBRATED,
        StageStatus.MODEL_UNAVAILABLE,
        StageStatus.AVAILABLE,
    ]


def test_pipeline_reflects_active_registry_entry(session: Session) -> None:
    """A registry row (test-only metadata, no predictions) makes exactly one stage available."""
    mv = ModelVersion(
        task=ModelTask.PART_SEGMENTATION,
        name="registry-test",
        version="0.0.0-test",
        status=ModelVersionStatus.ACTIVE,
        activated_at=datetime.now(UTC),
        class_map={"0": "label_a"},
    )
    session.add(mv)
    session.commit()
    stages = {s.key: s for s in build_pipeline_status({ModelTask.PART_SEGMENTATION: mv})}
    assert stages["part_segmentation"].status is StageStatus.AVAILABLE
    assert stages["part_segmentation"].model_version is not None
    assert stages["part_segmentation"].model_version.class_map == {0: "label_a"}
    assert stages["damage_segmentation"].status is StageStatus.MODEL_UNAVAILABLE
