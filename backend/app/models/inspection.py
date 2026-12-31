"""Vehicles, inspections and their images."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.db.types import UTCDateTime, utcnow
from app.models.enums import ImageStatus, InspectionStatus, ViewAngle

if TYPE_CHECKING:
    from app.models.identity import User
    from app.models.inference import InferenceRun
    from app.models.report import InspectionReport


class Vehicle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Optional vehicle context. Licence plates and VINs are deliberately not collected."""

    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("year IS NULL OR year >= 1886", name="year_plausible"),
        Index("ix_vehicles_owner_user_id", "owner_user_id"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    make: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(80))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    body_type: Mapped[str | None] = mapped_column(String(40))
    nickname: Mapped[str | None] = mapped_column(String(120))

    owner: Mapped[User] = relationship(back_populates="vehicles")


class Inspection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Analysis status is not stored here; it comes from the latest ``inference_runs`` row."""

    __tablename__ = "inspections"
    __table_args__ = (
        Index("ix_inspections_owner_user_id_created_at", "owner_user_id", "created_at"),
    )

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(), ForeignKey("vehicles.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[InspectionStatus] = mapped_column(
        str_enum(InspectionStatus, "inspection_status"),
        default=InspectionStatus.DRAFT,
        nullable=False,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    owner: Mapped[User] = relationship(back_populates="inspections")
    vehicle: Mapped[Vehicle | None] = relationship()
    images: Mapped[list[InspectionImage]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan", passive_deletes=True
    )
    inference_runs: Mapped[list[InferenceRun]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan", passive_deletes=True
    )
    reports: Mapped[list[InspectionReport]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan", passive_deletes=True
    )


class InspectionImage(UUIDPrimaryKeyMixin, Base):
    """Metadata of a sanitised, canonical image. The pixels live in storage, never in the DB."""

    __tablename__ = "inspection_images"
    __table_args__ = (
        UniqueConstraint("inspection_id", "sha256"),
        CheckConstraint("width > 0 AND height > 0", name="positive_dimensions"),
        CheckConstraint("size_bytes > 0", name="positive_size"),
        CheckConstraint("length(sha256) = 64", name="sha256_length"),
        CheckConstraint(
            "(status = 'rejected') = (rejection_reason IS NOT NULL)",
            name="rejection_reason_iff_rejected",
        ),
        Index("ix_inspection_images_inspection_id_uploaded_at", "inspection_id", "uploaded_at"),
    )

    inspection_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(), ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    thumbnail_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    width: Mapped[int] = mapped_column(nullable=False)
    height: Mapped[int] = mapped_column(nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    declared_view: Mapped[ViewAngle | None] = mapped_column(str_enum(ViewAngle, "view_angle"))
    status: Mapped[ImageStatus] = mapped_column(
        str_enum(ImageStatus, "image_status"), default=ImageStatus.VALIDATED, nullable=False
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(200))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    inspection: Mapped[Inspection] = relationship(back_populates="images")
