"""Immutable inspection report snapshots."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDPrimaryKeyMixin
from app.db.types import JSONDocument, UTCDateTime, utcnow

if TYPE_CHECKING:
    from app.models.inference import InferenceRun
    from app.models.inspection import Inspection


class InspectionReport(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "inspection_reports"
    __table_args__ = (
        UniqueConstraint("inspection_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    inspection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False
    )
    inference_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inference_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(nullable=False)
    template_version: Mapped[str] = mapped_column(String(40), nullable=False)
    # Denormalised copy of everything rendered (findings, statuses, model versions, disclaimers).
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONDocument, nullable=False)
    # Unused: the PDF is drawn from the snapshot at download time.
    pdf_storage_key: Mapped[str | None] = mapped_column(String(255))
    generated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(), ForeignKey("users.id", ondelete="SET NULL")
    )
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    inspection: Mapped[Inspection] = relationship(back_populates="reports")
    inference_run: Mapped[InferenceRun] = relationship()
