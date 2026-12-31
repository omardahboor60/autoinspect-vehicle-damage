"""Local storage adapter: safe keys, atomic writes, deletion and failure recovery."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest

from app.core.errors import InvalidStorageKeyError, StorageError
from app.storage import LocalFileStorage, StorageBackend, image_keys, validate_key


def test_implements_protocol(storage: LocalFileStorage) -> None:
    assert isinstance(storage, StorageBackend)


def test_put_get_exists_delete(storage: LocalFileStorage) -> None:
    key = "inspections/abc/images/def.jpg"
    stored = storage.put(key, b"data", content_type="image/jpeg")
    assert stored.size_bytes == 4
    assert storage.exists(key)
    assert storage.get(key) == b"data"
    assert storage.delete(key) is True
    assert not storage.exists(key)
    assert storage.delete(key) is False  # idempotent
    with pytest.raises(KeyError):
        storage.get(key)


def test_delete_prunes_empty_directories(storage: LocalFileStorage) -> None:
    storage.put("inspections/abc/images/one.jpg", b"1", content_type="image/jpeg")
    storage.delete("inspections/abc/images/one.jpg")
    assert not (storage.root / "inspections").exists()
    assert storage.root.exists()


def test_put_refuses_to_overwrite(storage: LocalFileStorage) -> None:
    storage.put("a/b.jpg", b"1", content_type="image/jpeg")
    with pytest.raises(StorageError):
        storage.put("a/b.jpg", b"2", content_type="image/jpeg")
    assert storage.get("a/b.jpg") == b"1"


@pytest.mark.parametrize(
    "key",
    [
        "../escape.jpg",
        "a/../../escape.jpg",
        "/absolute.jpg",
        "C:/windows/system32.jpg",
        "a\\b.jpg",
        "UPPER.jpg",
        "a//b.jpg",
        "",
        ".hidden",
        "a/b.jpg/",
        "x" * 300,
        "a/b.tar.gz",
    ],
)
def test_unsafe_keys_rejected(storage: LocalFileStorage, key: str) -> None:
    with pytest.raises(InvalidStorageKeyError):
        storage.put(key, b"x", content_type="image/jpeg")
    with pytest.raises(InvalidStorageKeyError):
        storage.delete(key)


def test_generated_keys_are_opaque() -> None:
    inspection_id, image_id = uuid.uuid4(), uuid.uuid4()
    image_key, thumb_key = image_keys(inspection_id, image_id, "jpg")
    assert image_key == f"inspections/{inspection_id.hex}/images/{image_id.hex}.jpg"
    assert thumb_key.endswith(f"/thumbnails/{image_id.hex}.jpg")
    assert validate_key(image_key) == image_key


def test_symlink_escape_blocked(storage: LocalFileStorage, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = storage.root / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not permitted on this system")
    with pytest.raises(InvalidStorageKeyError):
        storage.put("linked/file.jpg", b"x", content_type="image/jpeg")
    assert list(outside.iterdir()) == []


def test_failed_write_leaves_no_partial_file(
    storage: LocalFileStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_replace(self: Path, target: Path) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", broken_replace)
    with pytest.raises(StorageError):
        storage.put("a/b.jpg", b"data", content_type="image/jpeg")
    monkeypatch.undo()
    leftovers = [p for p in storage.root.rglob("*") if p.is_file()]
    assert leftovers == []


def test_health_check(storage: LocalFileStorage, tmp_path: Path) -> None:
    assert storage.health_check() is True
    blocker = tmp_path / "not-a-dir"
    blocker.write_bytes(b"")
    assert LocalFileStorage(blocker).health_check() is False
