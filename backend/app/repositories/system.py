"""Read-only queries used by health and system-status services."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import InferenceRun, ModelVersion
from app.models.enums import InferenceRunStatus, ModelTask, ModelVersionStatus


class SystemRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def ping(self) -> None:
        self.session.execute(text("SELECT 1"))

    def current_migration_revision(self) -> str | None:
        try:
            row = self.session.execute(text("SELECT version_num FROM alembic_version")).first()
        except Exception:
            return None
        return str(row[0]) if row else None

    def active_model_versions(self) -> dict[ModelTask, ModelVersion]:
        stmt = select(ModelVersion).where(ModelVersion.status == ModelVersionStatus.ACTIVE)
        return {mv.task: mv for mv in self.session.scalars(stmt)}

    def queue(self) -> dict[InferenceRunStatus, tuple[int, datetime]]:
        """Unfinished analyses: number and creation time of the oldest, per status."""
        stmt = (
            select(
                InferenceRun.status,
                func.count(InferenceRun.id),
                func.min(InferenceRun.created_at),
            )
            .where(
                InferenceRun.status.in_([InferenceRunStatus.QUEUED, InferenceRunStatus.PROCESSING])
            )
            .group_by(InferenceRun.status)
        )
        return {
            InferenceRunStatus(s): (int(n), oldest) for s, n, oldest in self.session.execute(stmt)
        }
