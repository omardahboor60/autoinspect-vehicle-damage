"""Model and configuration registry.

Rows are created only from real training/calibration artefacts (Phase 6/7). No rows are
seeded: while this table has no ``active`` version for a task, that pipeline stage is
reported as unavailable.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum
from app.db.types import JSONDocument, UTCDateTime
from app.models.enums import ModelTask, ModelVersionStatus


class ModelVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("task", "name", "version"),
        CheckConstraint(
            "artifact_sha256 IS NULL OR length(artifact_sha256) = 64", name="artifact_sha256_length"
        ),
        CheckConstraint(
            "status <> 'active' OR (activated_at IS NOT NULL AND retired_at IS NULL)",
            name="active_has_activation_time",
        ),
        # At most one active version per task. SQLite and PostgreSQL both support partial
        # unique indexes, so this is enforced by the database on both.
        Index(
            "uq_model_versions_one_active_per_task",
            "task",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
    )

    task: Mapped[ModelTask] = mapped_column(str_enum(ModelTask, "model_task"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    framework: Mapped[str | None] = mapped_column(String(120))
    artifact_uri: Mapped[str | None] = mapped_column(Text)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64))
    class_map: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    preprocessing: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    # Association parameters / severity thresholds. Empty until calibrated; never invented.
    config: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    training_data_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    training_run_ref: Mapped[str | None] = mapped_column(String(200))
    eval_report_uri: Mapped[str | None] = mapped_column(Text)
    # Copied programmatically from the generated evaluation report. Never hand-entered.
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONDocument)
    status: Mapped[ModelVersionStatus] = mapped_column(
        str_enum(ModelVersionStatus, "model_version_status"),
        default=ModelVersionStatus.REGISTERED,
        nullable=False,
    )
    activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    retired_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
