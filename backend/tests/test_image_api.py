"""Image endpoints: upload validation, private delivery, deletion and storage failures."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import StorageError
from app.services.file_cleanup import find_orphans
from app.storage import LocalFileStorage
from tests.conftest import PHOTO, SignedIn, image_bytes, upload


@pytest.fixture
def inspection_id(alice: SignedIn) -> str:
    res = alice.post("/inspections", json={"title": "Photos"})
    return str(res.json()["id"])


def _files(settings: Settings) -> list[Path]:
    return [p for p in settings.storage_path.rglob("*") if p.is_file()]


def test_upload_list_get_and_content(alice: SignedIn, inspection_id: str) -> None:
    res = upload(
        alice,
        inspection_id,
        image_bytes("PNG", size=PHOTO),
        name="../../etc/passwd.png",
        declared_view="front_left",
    )
    assert res.status_code == 201, res.text
    img = res.json()
    assert img["content_type"] == "image/png"
    assert img["original_filename"] == "passwd.png"
    assert img["declared_view"] == "front_left"
    assert img["width"] == 400 and img["height"] == 300 and len(img["sha256"]) == 64
    assert img["content_url"] == f"/api/v1/inspections/{inspection_id}/images/{img['id']}/content"
    assert "uploads" not in res.text and ":\\" not in res.text  # no filesystem paths

    listing = alice.get(f"/inspections/{inspection_id}/images").json()
    assert listing["total"] == 1 and listing["max_images"] == 20
    assert alice.get(f"/inspections/{inspection_id}/images/{img['id']}").json()["id"] == img["id"]

    original = alice.client.get(img["content_url"])
    assert original.status_code == 200
    assert original.headers["content-type"] == "image/png"
    assert original.headers["cache-control"] == "private, max-age=300"
    assert original.headers["x-content-type-options"] == "nosniff"
    thumb = alice.client.get(img["thumbnail_url"])
    assert thumb.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(thumb.content)) as t:
        assert max(t.size) <= 480
    cached = alice.client.get(
        img["content_url"], headers={"If-None-Match": original.headers["etag"]}
    )
    assert cached.status_code == 304


def test_exif_and_gps_removed_on_upload(alice: SignedIn, inspection_id: str) -> None:
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x8825] = {1: "N", 2: (31.0, 57.0, 0.0)}  # GPS IFD
    exif[0x0112] = 6  # orientation: rotate 90
    data = image_bytes("JPEG", size=(400, 300), exif=exif.tobytes())
    img = upload(alice, inspection_id, data).json()
    assert (img["width"], img["height"]) == (300, 400)  # orientation applied
    stored = alice.client.get(img["content_url"]).content
    with Image.open(io.BytesIO(stored)) as out:
        assert not out.getexif()
        assert "exif" not in out.info
    assert b"SecretCam" not in stored


@pytest.mark.parametrize(
    ("data", "name", "status", "code"),
    [
        (b"", "empty.jpg", 422, "FILE_EMPTY"),
        (b"%PDF-1.7 not an image", "doc.jpg", 415, "IMAGE_UNSUPPORTED_FORMAT"),
        (image_bytes("GIF", size=PHOTO), "anim.gif", 415, "IMAGE_UNSUPPORTED_FORMAT"),
        (image_bytes("JPEG", size=PHOTO)[:400], "truncated.jpg", 422, "IMAGE_UNDECODABLE"),
        (image_bytes("JPEG", size=(100, 100)), "tiny.jpg", 422, "IMAGE_DIMENSIONS_OUT_OF_RANGE"),
    ],
)
def test_invalid_uploads_rejected(
    alice: SignedIn,
    inspection_id: str,
    migrated_settings: Settings,
    data: bytes,
    name: str,
    status: int,
    code: str,
) -> None:
    res = upload(alice, inspection_id, data, name=name)
    assert res.status_code == status, res.text
    assert res.json()["code"] == code
    assert not _files(migrated_settings)


def test_oversized_upload_rejected(alice: SignedIn, inspection_id: str) -> None:
    big = b"\xff\xd8" + b"0" * (15 * 1024 * 1024 + 10)
    res = upload(alice, inspection_id, big)
    assert res.status_code == 413
    assert res.json()["code"] == "FILE_TOO_LARGE"


def test_duplicate_and_limit(alice: SignedIn, inspection_id: str) -> None:
    data = image_bytes(size=PHOTO)
    assert upload(alice, inspection_id, data).status_code == 201
    dup = upload(alice, inspection_id, data, name="again.jpg")
    assert dup.status_code == 409 and dup.json()["code"] == "IMAGE_DUPLICATE"
    other = alice.post("/inspections", json={"title": "Other"}).json()["id"]
    assert upload(alice, other, data).status_code == 201  # same photo, other inspection


def test_image_limit_per_inspection(alice: SignedIn, inspection_id: str) -> None:
    for i in range(20):
        assert (
            upload(
                alice,
                inspection_id,
                image_bytes(size=PHOTO, color=(i * 12, 240 - i * 9, (i * 37) % 256)),
            ).status_code
            == 201
        )
    res = upload(alice, inspection_id, image_bytes(size=PHOTO, color=(99, 99, 99)))
    assert res.status_code == 409 and res.json()["code"] == "IMAGE_LIMIT_REACHED"


def test_photos_locked_when_ready(alice: SignedIn, inspection_id: str) -> None:
    img = upload(alice, inspection_id, image_bytes(size=PHOTO)).json()
    alice.patch(f"/inspections/{inspection_id}", json={"status": "ready"})
    res = upload(alice, inspection_id, image_bytes(size=PHOTO, color=(5, 5, 5)))
    assert res.status_code == 409 and res.json()["code"] == "INSPECTION_NOT_EDITABLE"
    assert alice.delete(f"/inspections/{inspection_id}/images/{img['id']}").status_code == 409


def test_delete_image_removes_files(
    alice: SignedIn, inspection_id: str, migrated_settings: Settings
) -> None:
    img = upload(alice, inspection_id, image_bytes(size=PHOTO)).json()
    assert len(_files(migrated_settings)) == 2
    res = alice.delete(f"/inspections/{inspection_id}/images/{img['id']}")
    assert res.json() == {"id": img["id"], "removed_files": 2, "pending_cleanup_files": 0}
    assert not _files(migrated_settings)
    assert alice.client.get(img["content_url"]).status_code == 404


def test_upload_storage_failure_leaves_nothing(
    alice: SignedIn,
    inspection_id: str,
    migrated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_put = LocalFileStorage.put
    calls = {"n": 0}

    def flaky_put(self: LocalFileStorage, key: str, data: bytes, *, content_type: str) -> object:
        calls["n"] += 1
        if calls["n"] == 2:  # the thumbnail write fails after the original was written
            raise StorageError("disk full")
        return real_put(self, key, data, content_type=content_type)

    monkeypatch.setattr(LocalFileStorage, "put", flaky_put)
    res = upload(alice, inspection_id, image_bytes(size=PHOTO))
    assert res.status_code == 500 and res.json()["code"] == "STORAGE_ERROR"
    assert "disk full" not in res.text
    assert not _files(migrated_settings)
    assert alice.get(f"/inspections/{inspection_id}").json()["image_count"] == 0


def test_delete_with_locked_file_reports_pending_cleanup(
    alice: SignedIn,
    inspection_id: str,
    migrated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    session_factory: sessionmaker[Session],
) -> None:
    upload(alice, inspection_id, image_bytes(size=PHOTO))

    def locked_delete(self: LocalFileStorage, key: str) -> bool:
        raise StorageError("file in use")

    monkeypatch.setattr(LocalFileStorage, "delete", locked_delete)
    res = alice.delete(f"/inspections/{inspection_id}")
    assert res.status_code == 200
    assert res.json()["pending_cleanup_files"] == 2
    assert alice.get(f"/inspections/{inspection_id}").status_code == 404  # DB is consistent
    monkeypatch.undo()

    storage = LocalFileStorage(migrated_settings.storage_path)
    with session_factory() as s:
        assert find_orphans(s, storage, min_age_seconds=3600) == []  # too recent: kept
        orphans = find_orphans(s, storage, min_age_seconds=0, now=10**12)
    assert len(orphans) == 2
    for o in orphans:
        storage.delete(o.key)
    assert not _files(migrated_settings)


def test_orphan_scan_ignores_unrelated_files(
    migrated_settings: Settings,
    session_factory: sessionmaker[Session],
    alice: SignedIn,
    inspection_id: str,
) -> None:
    upload(alice, inspection_id, image_bytes(size=PHOTO))  # referenced: never an orphan
    root = migrated_settings.storage_path
    (root / "notes.txt").write_text("not ours")
    (root / "inspections" / "README").write_text("x")
    (root / "inspections" / "ABC").mkdir()
    (root / "inspections" / "ABC" / "Upper.JPG").write_bytes(b"x")
    storage = LocalFileStorage(root)
    with session_factory() as s:
        assert find_orphans(s, storage, min_age_seconds=0, now=10**12) == []
