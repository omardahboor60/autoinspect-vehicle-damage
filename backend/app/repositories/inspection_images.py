"""Data access for vehicles, inspections and their images (no business rules here).

Every ``*_owned`` method filters by the owner in SQL, so a resource that belongs to another
user is indistinguishable from one that does not exist.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from enum import StrEnum

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import InferenceRun, Inspection, InspectionImage, Vehicle
from app.models.enums import InferenceRunStatus, InspectionStatus


class InspectionSort(StrEnum):
    NEWEST = "newest"
    OLDEST = "oldest"
    UPDATED = "updated"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class VehicleRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_owned(self, owner_id: uuid.UUID, vehicle_id: uuid.UUID) -> Vehicle | None:
        stmt = select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.owner_user_id == owner_id)
        return self.session.scalars(stmt).first()

    def exists(self, vehicle_id: uuid.UUID) -> bool:
        return self.session.get(Vehicle, vehicle_id) is not None

    def list_owned(self, owner_id: uuid.UUID, limit: int = 200) -> list[Vehicle]:
        stmt = (
            select(Vehicle)
            .where(Vehicle.owner_user_id == owner_id)
            .order_by(Vehicle.created_at.desc(), Vehicle.id)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))

    def inspection_counts(self, vehicle_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not vehicle_ids:
            return {}
        stmt = (
            select(Inspection.vehicle_id, func.count(Inspection.id))
            .where(Inspection.vehicle_id.in_(vehicle_ids))
            .group_by(Inspection.vehicle_id)
        )
        return {vid: int(n) for vid, n in self.session.execute(stmt) if vid is not None}

    def add(self, vehicle: Vehicle) -> Vehicle:
        self.session.add(vehicle)
        self.session.flush()
        return vehicle

    def delete(self, vehicle: Vehicle) -> None:
        self.session.delete(vehicle)
        self.session.flush()


class InspectionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, inspection_id: uuid.UUID) -> Inspection | None:
        return self.session.get(Inspection, inspection_id)

    def get_owned(
        self, owner_id: uuid.UUID, inspection_id: uuid.UUID, *, with_images: bool = False
    ) -> Inspection | None:
        stmt = select(Inspection).where(
            Inspection.id == inspection_id, Inspection.owner_user_id == owner_id
        )
        if with_images:
            stmt = stmt.options(selectinload(Inspection.images), selectinload(Inspection.vehicle))
        return self.session.scalars(stmt).first()

    def _filtered(
        self, owner_id: uuid.UUID, query: str | None, status: InspectionStatus | None
    ) -> Select[tuple[Inspection]]:
        stmt = select(Inspection).where(Inspection.owner_user_id == owner_id)
        if status is not None:
            stmt = stmt.where(Inspection.status == status)
        if query:
            pattern = f"%{_escape_like(query.lower())}%"
            stmt = stmt.outerjoin(Vehicle, Inspection.vehicle_id == Vehicle.id).where(
                or_(
                    func.lower(Inspection.title).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Inspection.notes, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Vehicle.make, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Vehicle.model, "")).like(pattern, escape="\\"),
                    func.lower(func.coalesce(Vehicle.nickname, "")).like(pattern, escape="\\"),
                )
            )
        return stmt

    def list_owned(
        self,
        owner_id: uuid.UUID,
        *,
        query: str | None,
        status: InspectionStatus | None,
        sort: InspectionSort,
        offset: int,
        limit: int,
    ) -> tuple[list[Inspection], int]:
        base = self._filtered(owner_id, query, status)
        total = self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        order = {
            InspectionSort.NEWEST: (Inspection.created_at.desc(), Inspection.id.desc()),
            InspectionSort.OLDEST: (Inspection.created_at.asc(), Inspection.id.asc()),
            InspectionSort.UPDATED: (Inspection.updated_at.desc(), Inspection.id.desc()),
        }[sort]
        stmt = (
            base.options(selectinload(Inspection.vehicle))
            .order_by(*order)
            .offset(offset)
            .limit(limit)
        )
        return list(self.session.scalars(stmt)), int(total)

    def status_counts(self, owner_id: uuid.UUID) -> dict[InspectionStatus, int]:
        stmt = (
            select(Inspection.status, func.count(Inspection.id))
            .where(Inspection.owner_user_id == owner_id)
            .group_by(Inspection.status)
        )
        return {InspectionStatus(s): int(n) for s, n in self.session.execute(stmt)}

    def analysis_counts(self, owner_id: uuid.UUID) -> dict[InferenceRunStatus, int]:
        """Inspections per status of their latest analysis; those without one are left out."""
        latest = (
            select(
                InferenceRun.status,
                func.row_number()
                .over(
                    partition_by=InferenceRun.inspection_id,
                    order_by=(InferenceRun.created_at.desc(), InferenceRun.id),
                )
                .label("position"),
            )
            .join(Inspection, Inspection.id == InferenceRun.inspection_id)
            .where(Inspection.owner_user_id == owner_id)
            .subquery()
        )
        stmt = (
            select(latest.c.status, func.count())
            .where(latest.c.position == 1)
            .group_by(latest.c.status)
        )
        return {InferenceRunStatus(s): int(n) for s, n in self.session.execute(stmt)}

    def ids_owned(self, owner_id: uuid.UUID) -> list[uuid.UUID]:
        stmt = select(Inspection.id).where(Inspection.owner_user_id == owner_id)
        return list(self.session.scalars(stmt))

    def add(self, inspection: Inspection) -> Inspection:
        self.session.add(inspection)
        self.session.flush()
        return inspection

    def delete(self, inspection: Inspection) -> None:
        self.session.delete(inspection)
        self.session.flush()


class InspectionImageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, image_id: uuid.UUID) -> InspectionImage | None:
        return self.session.get(InspectionImage, image_id)

    def get_in_inspection(
        self, inspection_id: uuid.UUID, image_id: uuid.UUID
    ) -> InspectionImage | None:
        stmt = select(InspectionImage).where(
            InspectionImage.id == image_id, InspectionImage.inspection_id == inspection_id
        )
        return self.session.scalars(stmt).first()

    def find_by_sha256(self, inspection_id: uuid.UUID, sha256: str) -> InspectionImage | None:
        stmt = select(InspectionImage).where(
            InspectionImage.inspection_id == inspection_id, InspectionImage.sha256 == sha256
        )
        return self.session.scalars(stmt).first()

    def list_for_inspection(self, inspection_id: uuid.UUID) -> list[InspectionImage]:
        stmt = (
            select(InspectionImage)
            .where(InspectionImage.inspection_id == inspection_id)
            .order_by(InspectionImage.uploaded_at, InspectionImage.id)
        )
        return list(self.session.scalars(stmt))

    def count_for_inspection(self, inspection_id: uuid.UUID) -> int:
        stmt = select(func.count(InspectionImage.id)).where(
            InspectionImage.inspection_id == inspection_id
        )
        return int(self.session.scalar(stmt) or 0)

    def counts_and_covers(
        self, inspection_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[int, uuid.UUID | None]]:
        """Image count and first image id per inspection (for list thumbnails)."""
        if not inspection_ids:
            return {}
        stmt = (
            select(InspectionImage.inspection_id, InspectionImage.id)
            .where(InspectionImage.inspection_id.in_(inspection_ids))
            .order_by(InspectionImage.uploaded_at, InspectionImage.id)
        )
        result: dict[uuid.UUID, tuple[int, uuid.UUID | None]] = {}
        for insp_id, img_id in self.session.execute(stmt):
            count, cover = result.get(insp_id, (0, None))
            result[insp_id] = (count + 1, cover or img_id)
        return result

    def total_for_owner(self, owner_id: uuid.UUID) -> int:
        stmt = (
            select(func.count(InspectionImage.id))
            .join(Inspection, Inspection.id == InspectionImage.inspection_id)
            .where(Inspection.owner_user_id == owner_id)
        )
        return int(self.session.scalar(stmt) or 0)

    def all_storage_keys(self) -> set[str]:
        keys: set[str] = set()
        for key, thumb in self.session.execute(
            select(InspectionImage.storage_key, InspectionImage.thumbnail_key)
        ):
            keys.add(key)
            if thumb:
                keys.add(thumb)
        return keys

    def add(self, image: InspectionImage) -> InspectionImage:
        self.session.add(image)
        self.session.flush()
        return image

    def delete(self, image: InspectionImage) -> None:
        self.session.delete(image)
        self.session.flush()
