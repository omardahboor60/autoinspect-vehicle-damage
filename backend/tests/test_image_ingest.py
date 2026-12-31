"""Image ingest service: files on disk + metadata row, duplicates, recovery and deletion."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    DuplicateImageError,
    NotFoundError,
    StorageError,
    UnsupportedImageFormatError,
)
from app.models import Inspection, InspectionImage
from app.models.enums import ImageStatus, ViewAngle
from app.services.image_ingest import ImageIngestService
from app.services.image_processing import ImageLimits
from app.storage import LocalFileStorage
from tests.conftest import image_bytes


def _files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file()]


def _count(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(InspectionImage)) or 0)


@pytest.fixture
def service(session: Session, storage: LocalFileStorage, limits: ImageLimits) -> ImageIngestService:
    return ImageIngestService(session, storage, limits)


def test_ingest_stores_files_and_metadata(
    service: ImageIngestService, session: Session, storage: LocalFileStorage, inspection: Inspection
) -> None:
    image = service.ingest(
        inspection_id=inspection.id,
        data=image_bytes("JPEG"),
        filename="C:\\Users\\someone\\Desktop\\front bumper.JPG",
        declared_view=ViewAngle.FRONT,
    )
    session.commit()

    assert image.status is ImageStatus.VALIDATED
    assert image.original_filename == "front bumper.JPG"
    assert image.declared_view is ViewAngle.FRONT
    assert (image.width, image.height) == (320, 240)
    assert len(image.sha256) == 64
    # Keys are opaque and contain no user-supplied text.
    assert "bumper" not in image.storage_key
    assert image.storage_key.startswith(f"inspections/{inspection.id.hex}/images/")
    assert image.thumbnail_key is not None
    assert storage.exists(image.storage_key) and storage.exists(image.thumbnail_key)
    assert image.size_bytes == len(storage.get(image.storage_key))
    # Files live on disk; the DB holds only references and metadata.
    assert len(_files(storage.root)) == 2


def test_traversal_filename_is_sanitised(
    service: ImageIngestService, session: Session, inspection: Inspection
) -> None:
    image = service.ingest(
        inspection_id=inspection.id, data=image_bytes("PNG"), filename="../../etc/passwd\x00.png"
    )
    session.commit()
    assert "/" not in image.original_filename
    assert ".." not in image.original_filename
    assert "\x00" not in image.original_filename


def test_duplicate_image_rejected(
    service: ImageIngestService, session: Session, storage: LocalFileStorage, inspection: Inspection
) -> None:
    data = image_bytes("PNG")
    service.ingest(inspection_id=inspection.id, data=data, filename="a.png")
    session.commit()
    with pytest.raises(DuplicateImageError):
        service.ingest(inspection_id=inspection.id, data=data, filename="b.png")
    session.rollback()
    assert _count(session) == 1
    assert len(_files(storage.root)) == 2


def test_same_image_allowed_in_another_inspection(
    service: ImageIngestService, session: Session, inspection: Inspection
) -> None:
    other = Inspection(owner_user_id=inspection.owner_user_id, title="Other")
    session.add(other)
    session.commit()
    data = image_bytes("PNG")
    service.ingest(inspection_id=inspection.id, data=data, filename="a.png")
    service.ingest(inspection_id=other.id, data=data, filename="a.png")
    session.commit()
    assert _count(session) == 2


def test_unknown_inspection(service: ImageIngestService) -> None:
    with pytest.raises(NotFoundError):
        service.ingest(inspection_id=uuid.uuid4(), data=image_bytes(), filename="a.jpg")


def test_invalid_image_writes_nothing(
    service: ImageIngestService, session: Session, storage: LocalFileStorage, inspection: Inspection
) -> None:
    with pytest.raises(UnsupportedImageFormatError):
        service.ingest(inspection_id=inspection.id, data=b"not an image", filename="x.jpg")
    assert _files(storage.root) == []
    assert _count(session) == 0


def test_storage_failure_rolls_back_written_files(
    service: ImageIngestService,
    session: Session,
    storage: LocalFileStorage,
    inspection: Inspection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_put = storage.put
    calls = {"n": 0}

    def failing_put(key: str, data: bytes, *, content_type: str) -> object:
        calls["n"] += 1
        if calls["n"] == 2:  # the thumbnail write fails after the image was written
            raise StorageError("simulated disk failure")
        return original_put(key, data, content_type=content_type)

    monkeypatch.setattr(storage, "put", failing_put)
    with pytest.raises(StorageError):
        service.ingest(inspection_id=inspection.id, data=image_bytes(), filename="a.jpg")
    session.rollback()
    assert _files(storage.root) == []
    assert _count(session) == 0


def test_database_failure_removes_stored_files(
    service: ImageIngestService,
    session: Session,
    storage: LocalFileStorage,
    inspection: Inspection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failing_add(image: InspectionImage) -> InspectionImage:
        raise IntegrityError("INSERT", {}, Exception("simulated race"))

    monkeypatch.setattr(service.images, "add", failing_add)
    with pytest.raises(DuplicateImageError):
        service.ingest(inspection_id=inspection.id, data=image_bytes(), filename="a.jpg")
    session.rollback()
    assert _files(storage.root) == []
    assert _count(session) == 0


def test_delete_after_commit(
    service: ImageIngestService, session: Session, storage: LocalFileStorage, inspection: Inspection
) -> None:
    image = service.ingest(inspection_id=inspection.id, data=image_bytes(), filename="a.jpg")
    session.commit()

    keys = service.delete_record(image.id)
    # Before commit the files are still present (a rollback would keep a consistent state).
    assert all(storage.exists(k) for k in keys)
    session.commit()
    result = service.purge_files(image.id, keys)

    assert set(result.removed_keys) == set(keys)
    assert result.failed_keys == ()
    assert _count(session) == 0
    assert _files(storage.root) == []


def test_delete_rolled_back_keeps_files(
    service: ImageIngestService, session: Session, storage: LocalFileStorage, inspection: Inspection
) -> None:
    image = service.ingest(inspection_id=inspection.id, data=image_bytes(), filename="a.jpg")
    session.commit()
    keys = service.delete_record(image.id)
    session.rollback()
    assert _count(session) == 1
    assert all(storage.exists(k) for k in keys)


def test_purge_failure_is_reported(
    service: ImageIngestService,
    session: Session,
    storage: LocalFileStorage,
    inspection: Inspection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    image = service.ingest(inspection_id=inspection.id, data=image_bytes(), filename="a.jpg")
    session.commit()
    keys = service.delete_record(image.id)
    session.commit()

    def failing_delete(key: str) -> bool:
        raise StorageError("locked")

    monkeypatch.setattr(storage, "delete", failing_delete)
    result = service.purge_files(image.id, keys)
    assert result.removed_keys == ()
    assert set(result.failed_keys) == set(keys)


def test_delete_unknown_image(service: ImageIngestService) -> None:
    with pytest.raises(NotFoundError):
        service.delete_record(uuid.uuid4())
