"""Vehicles, inspections and inspection photos, always scoped to one owner.

Authorization rule: every lookup goes through an ``*_owned`` repository method that filters by
``owner_user_id`` in SQL. A resource owned by someone else raises ``NotFoundError`` (404), so
its existence is not disclosed. Admins get no extra access here: no admin operation on other
users' data exists in Step 3.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import (
    AppError,
    IdConflictError,
    ImageLimitReachedError,
    InspectionHasNoImagesError,
    InspectionNotEditableError,
    NotFoundError,
)
from app.models import Inspection, InspectionImage, User, Vehicle
from app.models.enums import InferenceRunStatus, InspectionStatus, ViewAngle
from app.repositories import (
    InspectionImageRepository,
    InspectionRepository,
    InspectionSort,
    VehicleRepository,
)
from app.schemas.resources import (
    DeletionReport,
    InspectionCreate,
    InspectionImageRead,
    InspectionPage,
    InspectionRead,
    InspectionStats,
    InspectionSummary,
    InspectionUpdate,
    VehicleCreate,
    VehicleRead,
    VehicleUpdate,
)
from app.services.analysis_service import latest_run
from app.services.file_cleanup import purge_keys
from app.services.image_ingest import ImageIngestService
from app.services.image_processing import ImageLimits
from app.storage import StorageBackend, inspection_prefix

logger = logging.getLogger("autoinspect.inspections")

API_PREFIX = "/api/v1"
DEFAULT_TITLE = "Untitled inspection"


def image_urls(image: InspectionImage) -> tuple[str, str | None]:
    base = f"{API_PREFIX}/inspections/{image.inspection_id}/images/{image.id}/content"
    return base, (f"{base}?variant=thumbnail" if image.thumbnail_key else None)


def image_read(image: InspectionImage) -> InspectionImageRead:
    content_url, thumbnail_url = image_urls(image)
    return InspectionImageRead(
        id=image.id,
        original_filename=image.original_filename,
        content_type=image.content_type,
        width=image.width,
        height=image.height,
        size_bytes=image.size_bytes,
        sha256=image.sha256,
        declared_view=image.declared_view,
        status=image.status,
        uploaded_at=image.uploaded_at,
        content_url=content_url,
        thumbnail_url=thumbnail_url,
    )


def vehicle_read(vehicle: Vehicle, inspection_count: int = 0) -> VehicleRead:
    return VehicleRead(
        id=vehicle.id,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        body_type=vehicle.body_type,
        nickname=vehicle.nickname,
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
        inspection_count=inspection_count,
    )


@dataclass(frozen=True, slots=True)
class ImageContent:
    data: bytes
    content_type: str
    etag: str


class InspectionService:
    def __init__(
        self,
        session: Session,
        storage: StorageBackend,
        limits: ImageLimits,
        *,
        max_images: int,
    ) -> None:
        self.db = session
        self.storage = storage
        self.limits = limits
        self.max_images = max_images
        self.vehicles = VehicleRepository(session)
        self.inspections = InspectionRepository(session)
        self.images = InspectionImageRepository(session)

    # ================================================================== vehicles
    def _owned_vehicle(self, owner: User, vehicle_id: uuid.UUID) -> Vehicle:
        vehicle = self.vehicles.get_owned(owner.id, vehicle_id)
        if vehicle is None:
            raise NotFoundError("Vehicle not found.")
        return vehicle

    def _create_vehicle_row(self, owner: User, data: VehicleCreate) -> tuple[Vehicle, bool]:
        """Create (or, for a retried request with the same id, return) a vehicle."""
        if data.id is not None:
            existing = self.vehicles.get_owned(owner.id, data.id)
            if existing is not None:
                return existing, False
            if self.vehicles.exists(data.id):
                raise IdConflictError()
        vehicle = Vehicle(
            owner_user_id=owner.id,
            make=data.make,
            model=data.model,
            year=data.year,
            body_type=data.body_type,
            nickname=data.nickname,
        )
        if data.id is not None:
            vehicle.id = data.id
        return self.vehicles.add(vehicle), True

    def create_vehicle(self, owner: User, data: VehicleCreate) -> tuple[VehicleRead, bool]:
        vehicle, created = self._create_vehicle_row(owner, data)
        self.db.commit()
        return self.get_vehicle(owner, vehicle.id), created

    def list_vehicles(self, owner: User) -> list[VehicleRead]:
        vehicles = self.vehicles.list_owned(owner.id)
        counts = self.vehicles.inspection_counts([v.id for v in vehicles])
        return [vehicle_read(v, counts.get(v.id, 0)) for v in vehicles]

    def get_vehicle(self, owner: User, vehicle_id: uuid.UUID) -> VehicleRead:
        vehicle = self._owned_vehicle(owner, vehicle_id)
        return vehicle_read(
            vehicle, self.vehicles.inspection_counts([vehicle.id]).get(vehicle.id, 0)
        )

    def update_vehicle(
        self, owner: User, vehicle_id: uuid.UUID, data: VehicleUpdate
    ) -> VehicleRead:
        vehicle = self._owned_vehicle(owner, vehicle_id)
        for field in data.model_fields_set:
            setattr(vehicle, field, getattr(data, field))
        self.db.commit()
        return self.get_vehicle(owner, vehicle.id)

    def delete_vehicle(self, owner: User, vehicle_id: uuid.UUID) -> None:
        """Delete a saved vehicle. Inspections are kept: ``vehicle_id`` becomes NULL
        (``ON DELETE SET NULL``), so inspection history and photos are never cascade-deleted."""
        vehicle = self._owned_vehicle(owner, vehicle_id)
        self.vehicles.delete(vehicle)
        self.db.commit()
        # Rows updated by the database's ON DELETE SET NULL are not in the identity map.
        self.db.expire_all()

    # ================================================================== inspections
    def _owned_inspection(
        self, owner: User, inspection_id: uuid.UUID, *, with_images: bool = False
    ) -> Inspection:
        inspection = self.inspections.get_owned(owner.id, inspection_id, with_images=with_images)
        if inspection is None:
            raise NotFoundError("Inspection not found.")
        return inspection

    def _read(self, inspection: Inspection) -> InspectionRead:
        images = self.images.list_for_inspection(inspection.id)
        run = latest_run(self.db, inspection.id)
        vehicle = None
        if inspection.vehicle_id is not None:
            v = self.vehicles.get_owned(inspection.owner_user_id, inspection.vehicle_id)
            if v is not None:
                vehicle = vehicle_read(v, self.vehicles.inspection_counts([v.id]).get(v.id, 0))
        return InspectionRead(
            id=inspection.id,
            title=inspection.title,
            notes=inspection.notes,
            status=inspection.status,
            vehicle_id=inspection.vehicle_id,
            vehicle=vehicle,
            created_at=inspection.created_at,
            updated_at=inspection.updated_at,
            image_count=len(images),
            images=[image_read(i) for i in images],
            latest_run_status=run.status if run else None,
            max_images=self.max_images,
        )

    def create_inspection(self, owner: User, data: InspectionCreate) -> tuple[InspectionRead, bool]:
        if data.id is not None:
            existing = self.inspections.get_owned(owner.id, data.id)
            if existing is not None:  # retried request: return the first result
                return self._read(existing), False
            if self.inspections.get(data.id) is not None:
                raise IdConflictError()
        if data.vehicle_id is not None and data.vehicle is not None:
            raise AppError("Provide either vehicle_id or vehicle details, not both.")
        vehicle_id = data.vehicle_id
        if vehicle_id is not None:
            self._owned_vehicle(owner, vehicle_id)
        elif data.vehicle is not None and _has_vehicle_details(data.vehicle):
            vehicle, _ = self._create_vehicle_row(owner, data.vehicle)
            vehicle_id = vehicle.id
        inspection = Inspection(
            owner_user_id=owner.id,
            vehicle_id=vehicle_id,
            title=data.title or DEFAULT_TITLE,
            notes=data.notes or None,
            status=InspectionStatus.DRAFT,
        )
        if data.id is not None:
            inspection.id = data.id
        self.inspections.add(inspection)
        self.db.commit()
        return self._read(inspection), True

    def get_inspection(self, owner: User, inspection_id: uuid.UUID) -> InspectionRead:
        return self._read(self._owned_inspection(owner, inspection_id))

    def list_inspections(
        self,
        owner: User,
        *,
        page: int,
        page_size: int,
        query: str | None,
        status: InspectionStatus | None,
        sort: InspectionSort,
    ) -> InspectionPage:
        q = (query or "").strip()[:100] or None
        rows, total = self.inspections.list_owned(
            owner.id,
            query=q,
            status=status,
            sort=sort,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        covers = self.images.counts_and_covers([r.id for r in rows])
        counts = self.vehicles.inspection_counts([r.vehicle_id for r in rows if r.vehicle_id])
        items = []
        for row in rows:
            count, cover = covers.get(row.id, (0, None))
            items.append(
                InspectionSummary(
                    id=row.id,
                    title=row.title,
                    status=row.status,
                    vehicle=vehicle_read(row.vehicle, counts.get(row.vehicle.id, 0))
                    if row.vehicle
                    else None,
                    image_count=count,
                    cover_image_id=cover,
                    cover_thumbnail_url=(
                        f"{API_PREFIX}/inspections/{row.id}/images/{cover}/content?variant=thumbnail"
                        if cover
                        else None
                    ),
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                )
            )
        return InspectionPage(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=max(1, math.ceil(total / page_size)),
        )

    def stats(self, owner: User) -> InspectionStats:
        counts = self.inspections.status_counts(owner.id)
        runs = self.inspections.analysis_counts(owner.id)
        return InspectionStats(
            total=sum(counts.values()),
            draft=counts.get(InspectionStatus.DRAFT, 0),
            ready=counts.get(InspectionStatus.READY, 0),
            archived=counts.get(InspectionStatus.ARCHIVED, 0),
            images=self.images.total_for_owner(owner.id),
            vehicles=len(self.vehicles.list_owned(owner.id, limit=10_000)),
            analyses_in_progress=runs.get(InferenceRunStatus.QUEUED, 0)
            + runs.get(InferenceRunStatus.PROCESSING, 0),
            analyses_completed=runs.get(InferenceRunStatus.COMPLETED, 0)
            + runs.get(InferenceRunStatus.PARTIALLY_COMPLETED, 0),
            analyses_failed=runs.get(InferenceRunStatus.FAILED, 0),
        )

    def update_inspection(
        self, owner: User, inspection_id: uuid.UUID, data: InspectionUpdate
    ) -> InspectionRead:
        inspection = self._owned_inspection(owner, inspection_id)
        fields = data.model_fields_set
        if "title" in fields:
            inspection.title = data.title or DEFAULT_TITLE
        if "notes" in fields:
            inspection.notes = data.notes or None
        if "vehicle_id" in fields:
            if data.vehicle_id is not None:
                self._owned_vehicle(owner, data.vehicle_id)
            inspection.vehicle_id = data.vehicle_id
        if "status" in fields and data.status is not None:
            new_status = InspectionStatus(data.status)
            if new_status is InspectionStatus.READY and not self.images.count_for_inspection(
                inspection.id
            ):
                raise InspectionHasNoImagesError()
            inspection.status = new_status
        self.db.commit()
        return self._read(inspection)

    def delete_inspection(self, owner: User, inspection_id: uuid.UUID) -> DeletionReport:
        inspection = self._owned_inspection(owner, inspection_id)
        keys = self._keys_for([inspection.id])
        self.inspections.delete(inspection)  # images, runs, results, reports cascade in the DB
        self.db.commit()
        result = purge_keys(self.storage, keys)
        return DeletionReport(
            id=inspection_id, removed_files=result.removed, pending_cleanup_files=len(result.failed)
        )

    def delete_all_for_owner(self, owner: User) -> list[str]:
        """Keys of every stored file of ``owner`` (used before deleting the account)."""
        return self._keys_for(self.inspections.ids_owned(owner.id))

    def _keys_for(self, inspection_ids: list[uuid.UUID]) -> list[str]:
        keys: list[str] = []
        for inspection_id in inspection_ids:
            for image in self.images.list_for_inspection(inspection_id):
                keys.append(image.storage_key)
                if image.thumbnail_key:
                    keys.append(image.thumbnail_key)
            # Also any file under the inspection's own prefix (e.g. left by a failed cleanup).
            keys.extend(
                item.key for item in self.storage.list_keys(inspection_prefix(inspection_id))
            )
        return keys

    # ================================================================== images
    def _require_draft(self, inspection: Inspection) -> None:
        if inspection.status is not InspectionStatus.DRAFT:
            raise InspectionNotEditableError()

    def upload_image(
        self,
        owner: User,
        inspection_id: uuid.UUID,
        *,
        data: bytes,
        filename: str | None,
        declared_view: ViewAngle | None,
    ) -> InspectionImageRead:
        inspection = self._owned_inspection(owner, inspection_id)
        self._require_draft(inspection)
        if self.images.count_for_inspection(inspection.id) >= self.max_images:
            raise ImageLimitReachedError(
                f"An inspection can have at most {self.max_images} photos."
            )
        ingest = ImageIngestService(self.db, self.storage, self.limits)
        record = ingest.ingest(
            inspection_id=inspection.id, data=data, filename=filename, declared_view=declared_view
        )
        inspection.updated_at = record.uploaded_at
        try:
            self.db.commit()
        except BaseException:
            # The row never became durable: remove the files written for it.
            self.db.rollback()
            purge_keys(self.storage, [k for k in (record.storage_key, record.thumbnail_key) if k])
            raise
        return image_read(record)

    def list_images(self, owner: User, inspection_id: uuid.UUID) -> list[InspectionImageRead]:
        inspection = self._owned_inspection(owner, inspection_id)
        return [image_read(i) for i in self.images.list_for_inspection(inspection.id)]

    def _owned_image(
        self, owner: User, inspection_id: uuid.UUID, image_id: uuid.UUID
    ) -> tuple[Inspection, InspectionImage]:
        inspection = self._owned_inspection(owner, inspection_id)
        image = self.images.get_in_inspection(inspection.id, image_id)
        if image is None:
            raise NotFoundError("Image not found.")
        return inspection, image

    def get_image(
        self, owner: User, inspection_id: uuid.UUID, image_id: uuid.UUID
    ) -> InspectionImageRead:
        return image_read(self._owned_image(owner, inspection_id, image_id)[1])

    def image_content(
        self, owner: User, inspection_id: uuid.UUID, image_id: uuid.UUID, *, thumbnail: bool
    ) -> ImageContent:
        _, image = self._owned_image(owner, inspection_id, image_id)
        key = image.thumbnail_key if thumbnail and image.thumbnail_key else image.storage_key
        content_type = "image/jpeg" if key == image.thumbnail_key else image.content_type
        try:
            data = self.storage.get(key)
        except KeyError as exc:
            logger.error("stored file missing for image %s", image.id)
            raise NotFoundError("The image file is not available.") from exc
        etag = f'"{image.sha256[:32]}{"-t" if key == image.thumbnail_key else ""}"'
        return ImageContent(data=data, content_type=content_type, etag=etag)

    def delete_image(
        self, owner: User, inspection_id: uuid.UUID, image_id: uuid.UUID
    ) -> DeletionReport:
        inspection, image = self._owned_image(owner, inspection_id, image_id)
        self._require_draft(inspection)
        ingest = ImageIngestService(self.db, self.storage, self.limits)
        keys = ingest.delete_record(image.id)
        self.db.commit()
        result = ingest.purge_files(image.id, keys)
        return DeletionReport(
            id=image_id,
            removed_files=len(result.removed_keys),
            pending_cleanup_files=len(result.failed_keys),
        )


def _has_vehicle_details(v: VehicleCreate) -> bool:
    return any((v.make, v.model, v.year, v.body_type, v.nickname))
