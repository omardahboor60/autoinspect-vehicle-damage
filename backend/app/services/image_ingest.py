"""Store sanitised inspection images: files on disk, metadata in the database.

Not exposed over HTTP in Step 2: uploads become reachable only behind authentication and
ownership checks (Step 3). The service is complete and tested so Step 3 only adds routes.

Consistency rules between storage and database:

* Files are written **before** the row is flushed. If writing fails, nothing reaches the DB.
* If the DB flush fails (e.g. duplicate race, constraint error), the files just written are
  removed again (compensating action), so no orphan files remain.
* Deletion removes the row first (``delete_record``) and the files only after the caller
  commits (``purge_files``); a file that cannot be removed is reported back for a retryable
  cleanup job rather than silently ignored.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import DuplicateImageError, NotFoundError, StorageError
from app.core.security import sanitize_filename
from app.models import InspectionImage
from app.models.enums import ImageStatus, ViewAngle
from app.repositories import InspectionImageRepository, InspectionRepository
from app.services.image_processing import (
    THUMBNAIL_CONTENT_TYPE,
    ImageLimits,
    process_image,
)
from app.storage import StorageBackend, image_keys

logger = logging.getLogger("autoinspect.images")


@dataclass(frozen=True, slots=True)
class DeletionResult:
    image_id: uuid.UUID
    removed_keys: tuple[str, ...]
    failed_keys: tuple[str, ...]


class ImageIngestService:
    def __init__(self, session: Session, storage: StorageBackend, limits: ImageLimits) -> None:
        self.session = session
        self.storage = storage
        self.limits = limits
        self.inspections = InspectionRepository(session)
        self.images = InspectionImageRepository(session)

    def ingest(
        self,
        *,
        inspection_id: uuid.UUID,
        data: bytes,
        filename: str | None,
        declared_view: ViewAngle | None = None,
    ) -> InspectionImage:
        """Validate, sanitise and store one image. The caller owns the transaction."""
        if self.inspections.get(inspection_id) is None:
            raise NotFoundError("Inspection not found.")

        processed = process_image(data, self.limits)

        if self.images.find_by_sha256(inspection_id, processed.sha256) is not None:
            raise DuplicateImageError()

        image_id = uuid.uuid4()
        image_key, thumb_key = image_keys(inspection_id, image_id, processed.extension)

        written: list[str] = []
        try:
            self.storage.put(image_key, processed.data, content_type=processed.content_type)
            written.append(image_key)
            self.storage.put(thumb_key, processed.thumbnail, content_type=THUMBNAIL_CONTENT_TYPE)
            written.append(thumb_key)

            record = InspectionImage(
                id=image_id,
                inspection_id=inspection_id,
                storage_key=image_key,
                thumbnail_key=thumb_key,
                original_filename=sanitize_filename(filename),
                content_type=processed.content_type,
                width=processed.width,
                height=processed.height,
                size_bytes=processed.size_bytes,
                sha256=processed.sha256,
                declared_view=declared_view,
                status=ImageStatus.VALIDATED,
            )
            with self.session.begin_nested():
                self.images.add(record)
        except IntegrityError as exc:
            self._discard(written)
            raise DuplicateImageError() from exc
        except BaseException:
            self._discard(written)
            raise
        return record

    def delete_record(self, image_id: uuid.UUID) -> tuple[str, ...]:
        """Remove the image row in the caller's transaction; return the keys to purge.

        Files are purged only after the caller commits (``purge_files``), so a rolled-back
        transaction never leaves a row pointing at a deleted file.
        """
        image = self.images.get(image_id)
        if image is None:
            raise NotFoundError("Image not found.")
        keys = tuple(k for k in (image.storage_key, image.thumbnail_key) if k)
        self.images.delete(image)
        return keys

    def purge_files(self, image_id: uuid.UUID, keys: tuple[str, ...]) -> DeletionResult:
        """Delete stored files after commit. Failures are reported, never swallowed."""
        removed: list[str] = []
        failed: list[str] = []
        for key in keys:
            try:
                self.storage.delete(key)
                removed.append(key)
            except StorageError:
                logger.warning("could not delete stored object %s; needs cleanup", key)
                failed.append(key)
        return DeletionResult(
            image_id=image_id, removed_keys=tuple(removed), failed_keys=tuple(failed)
        )

    def _discard(self, keys: list[str]) -> None:
        for key in keys:
            try:
                self.storage.delete(key)
            except Exception:  # never mask the original error
                logger.warning("could not remove partially stored object %s", key)
