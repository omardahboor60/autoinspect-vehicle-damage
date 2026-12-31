"""Database integrity: foreign keys, cascades, CHECK constraints, transactions, types.

These tests insert rows into a throw-away database purely to prove that constraints reject
invalid states. The values are arbitrary test data, not predictions, and never leave tmp_path.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.db.session import transaction
from app.models import (
    DamageDetection,
    DamagePartAssociation,
    ImageAnalysis,
    InferenceRun,
    Inspection,
    InspectionImage,
    ModelVersion,
    PartSegment,
    RepairCostEstimate,
    SeverityAssessment,
    User,
)
from app.models.enums import (
    AssociationStatus,
    CostStatus,
    ImageAnalysisStatus,
    ModelTask,
    ModelVersionStatus,
    SeverityCategory,
    SeverityStatus,
)

SHA = "a" * 64
MASK = {"size": [10, 10], "counts": "test"}


def _user(session: Session, email: str = "someone@example.test") -> User:
    user = User(email=email, password_hash="x")
    session.add(user)
    session.flush()
    return user


def _image(session: Session, inspection: Inspection, sha: str = SHA) -> InspectionImage:
    img = InspectionImage(
        inspection_id=inspection.id,
        storage_key=f"inspections/{inspection.id.hex}/images/{uuid.uuid4().hex}.jpg",
        original_filename="a.jpg",
        content_type="image/jpeg",
        width=10,
        height=10,
        size_bytes=100,
        sha256=sha,
    )
    session.add(img)
    session.flush()
    return img


def _chain(session: Session, inspection: Inspection) -> tuple[ImageAnalysis, DamageDetection]:
    img = _image(session, inspection)
    run = InferenceRun(inspection_id=inspection.id)
    session.add(run)
    session.flush()
    analysis = ImageAnalysis(
        inference_run_id=run.id,
        image_id=img.id,
        status=ImageAnalysisStatus.PROCESSED,
        image_sha256=SHA,
    )
    session.add(analysis)
    session.flush()
    damage = DamageDetection(
        image_analysis_id=analysis.id,
        class_index=0,
        class_label="test_class",
        confidence=0.5,
        mask_rle=MASK,
        bbox=[0, 0, 1, 1],
        area_px=1,
    )
    session.add(damage)
    session.flush()
    return analysis, damage


def _assert_rejected(session: Session, obj: object) -> None:
    session.add(obj)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


# --------------------------------------------------------------------------- foreign keys
def test_foreign_keys_are_enforced(session: Session) -> None:
    _assert_rejected(session, Inspection(owner_user_id=uuid.uuid4(), title="orphan"))


def test_deleting_user_cascades(session: Session, inspection: Inspection) -> None:
    _image(session, inspection)
    session.commit()
    owner = session.get(User, inspection.owner_user_id)
    assert owner is not None
    session.delete(owner)
    session.commit()
    assert session.scalar(select(func.count()).select_from(Inspection)) == 0
    assert session.scalar(select(func.count()).select_from(InspectionImage)) == 0


def test_model_version_in_use_cannot_be_deleted(session: Session, inspection: Inspection) -> None:
    mv = ModelVersion(task=ModelTask.PART_SEGMENTATION, name="m", version="1")
    session.add(mv)
    session.flush()
    session.add(InferenceRun(inspection_id=inspection.id, part_model_version_id=mv.id))
    session.commit()
    session.delete(mv)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


# --------------------------------------------------------------------------- uniqueness
def test_duplicate_image_hash_within_inspection_rejected(
    session: Session, inspection: Inspection
) -> None:
    _image(session, inspection)
    session.commit()
    with pytest.raises(IntegrityError):
        _image(session, inspection)
    session.rollback()


def test_email_must_be_lowercase_and_unique(session: Session) -> None:
    _assert_rejected(session, User(email="Upper@Example.test", password_hash="x"))
    _user(session, "dup@example.test")
    session.commit()
    _assert_rejected(session, User(email="dup@example.test", password_hash="x"))


def test_only_one_active_model_per_task(session: Session) -> None:
    now = datetime.now(UTC)
    for version in ("1", "2"):
        session.add(
            ModelVersion(
                task=ModelTask.DAMAGE_SEGMENTATION,
                name="m",
                version=version,
                status=ModelVersionStatus.ACTIVE,
                activated_at=now,
            )
        )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_active_model_requires_activation_time(session: Session) -> None:
    _assert_rejected(
        session,
        ModelVersion(
            task=ModelTask.COST_REGRESSION, name="m", version="1", status=ModelVersionStatus.ACTIVE
        ),
    )


# --------------------------------------------------------------------------- honesty rules
def test_association_part_iff_assigned(session: Session, inspection: Inspection) -> None:
    _, damage = _chain(session, inspection)
    session.commit()
    _assert_rejected(
        session,
        DamagePartAssociation(damage_detection_id=damage.id, status=AssociationStatus.ASSIGNED),
    )


def test_severity_category_requires_assessed_status(
    session: Session, inspection: Inspection
) -> None:
    analysis, damage = _chain(session, inspection)
    part = PartSegment(
        image_analysis_id=analysis.id,
        class_index=0,
        class_label="test_part",
        confidence=0.5,
        mask_rle=MASK,
        bbox=[0, 0, 2, 2],
        area_px=4,
    )
    session.add(part)
    session.flush()
    assoc = DamagePartAssociation(
        damage_detection_id=damage.id,
        part_segment_id=part.id,
        status=AssociationStatus.ASSIGNED,
        intersection_px=1,
        damage_coverage=1.0,
    )
    session.add(assoc)
    session.commit()

    # An uncalibrated assessment may not carry a category.
    _assert_rejected(
        session,
        SeverityAssessment(
            association_id=assoc.id,
            status=SeverityStatus.UNCALIBRATED,
            damage_ratio=0.25,
            severity=SeverityCategory.MINOR,
        ),
    )
    # An uncalibrated assessment must still report the measured ratio.
    _assert_rejected(
        session, SeverityAssessment(association_id=assoc.id, status=SeverityStatus.UNCALIBRATED)
    )
    ok = SeverityAssessment(
        association_id=assoc.id, status=SeverityStatus.UNCALIBRATED, damage_ratio=0.25
    )
    session.add(ok)
    session.commit()

    # No amount without an estimate; no estimate without an amount.
    _assert_rejected(
        session,
        RepairCostEstimate(
            severity_assessment_id=ok.id,
            status=CostStatus.MODEL_UNAVAILABLE,
            point_estimate=Decimal("10.00"),
            currency="EUR",
        ),
    )
    _assert_rejected(
        session, RepairCostEstimate(severity_assessment_id=ok.id, status=CostStatus.ESTIMATED)
    )


def test_confidence_range_enforced(session: Session, inspection: Inspection) -> None:
    analysis, _ = _chain(session, inspection)
    session.commit()
    _assert_rejected(
        session,
        PartSegment(
            image_analysis_id=analysis.id,
            class_index=0,
            class_label="p",
            confidence=1.5,
            mask_rle=MASK,
            bbox=[0, 0, 1, 1],
            area_px=1,
        ),
    )


# --------------------------------------------------------------------------- transactions
def test_transaction_rolls_back_on_error(session: Session) -> None:
    with pytest.raises(RuntimeError), transaction(session):
        _user(session, "rollback@example.test")
        raise RuntimeError("abort")
    assert session.scalar(select(func.count()).select_from(User)) == 0


def test_transaction_commits(session: Session) -> None:
    with transaction(session):
        _user(session, "commit@example.test")
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(User)) == 1


def test_savepoint_rollback_keeps_outer_work(session: Session) -> None:
    _user(session, "outer@example.test")
    with pytest.raises(IntegrityError), session.begin_nested():
        _user(session, "outer@example.test")
    session.commit()
    assert session.scalar(select(func.count()).select_from(User)) == 1


# --------------------------------------------------------------------------- portable types
def test_timestamps_round_trip_as_aware_utc(session: Session) -> None:
    plus_two = timezone(timedelta(hours=2))
    user = _user(session)
    user.last_login_at = datetime(2026, 1, 2, 12, 0, tzinfo=plus_two)
    session.commit()
    session.expire_all()
    loaded = session.get(User, user.id)
    assert loaded is not None and loaded.last_login_at is not None
    assert loaded.last_login_at.tzinfo is UTC
    assert loaded.last_login_at == datetime(2026, 1, 2, 10, 0, tzinfo=UTC)
    assert loaded.created_at.tzinfo is UTC


def test_naive_datetimes_rejected(session: Session) -> None:
    user = _user(session)
    user.last_login_at = datetime(2026, 1, 1)
    with pytest.raises(StatementError):
        session.flush()
    session.rollback()
