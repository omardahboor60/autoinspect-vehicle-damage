"""Local filesystem storage backend (``backend/data/uploads`` by default).

* Paths are derived only from validated keys and are re-checked to stay inside the root
  after resolution (defence in depth against traversal and symlinks).
* Writes go to a temporary file in the same directory and are moved into place with
  ``os.replace``, so readers never see partial files and failures leave no debris.
* The directory is never mounted as a static route; images are served (Step 3+) only by an
  authorised endpoint after an ownership check.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path

from app.core.errors import InvalidStorageKeyError, StorageError
from app.storage.base import StoredKey, StoredObject, validate_key

logger = logging.getLogger("autoinspect.storage")

_PREFIX_RE = re.compile(r"^(?:[a-z0-9][a-z0-9_-]{0,63}/){1,8}$")


class LocalFileStorage:
    name = "local"

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    # ------------------------------------------------------------------ helpers
    def _path_for(self, key: str) -> Path:
        validate_key(key)
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise InvalidStorageKeyError("storage key resolves outside the storage root")
        return path

    def ensure_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ protocol
    def put(self, key: str, data: bytes, *, content_type: str) -> StoredObject:
        path = self._path_for(key)
        if path.exists():
            raise StorageError("an object with this key already exists")
        tmp_name: str | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            Path(tmp_name).replace(path)
            tmp_name = None
        except OSError as exc:
            logger.error("storage write failed for key %s: %s", key, exc.__class__.__name__)
            raise StorageError("could not write the file to storage") from exc
        finally:
            if tmp_name is not None:
                with contextlib.suppress(OSError):
                    Path(tmp_name).unlink()
        return StoredObject(key=key, size_bytes=len(data), content_type=content_type)

    def get(self, key: str) -> bytes:
        path = self._path_for(key)
        try:
            return path.read_bytes()
        except FileNotFoundError as exc:
            raise KeyError(key) from exc
        except OSError as exc:
            raise StorageError("could not read the file from storage") from exc

    def exists(self, key: str) -> bool:
        return self._path_for(key).is_file()

    def delete(self, key: str) -> bool:
        """Remove the file and prune now-empty parent directories inside the root.

        Note: on SSDs, copy-on-write or cloud-synced folders (e.g. OneDrive) an in-place
        overwrite does not guarantee physical erasure, so no overwrite is attempted; the file
        is unlinked and its key becomes unreachable through the application.
        """
        path = self._path_for(key)
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise StorageError("could not delete the file from storage") from exc
        self._prune_empty_dirs(path.parent)
        return True

    def health_check(self) -> bool:
        try:
            self.ensure_root()
            probe = self.root / f".probe-{uuid.uuid4().hex}"
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError:
            return False
        return True

    def list_keys(self, prefix: str) -> list[StoredKey]:
        """Files under ``prefix`` whose relative path is a valid application key.

        Temporary files (``.tmp-*``), probes and anything else that is not a valid key are
        never returned, so maintenance code cannot touch unrelated files.
        """
        if prefix and not _PREFIX_RE.fullmatch(prefix):
            raise InvalidStorageKeyError("storage prefix is not in the expected format")
        start = (self.root / prefix).resolve() if prefix else self.root
        if not start.is_relative_to(self.root) or not start.is_dir():
            return []
        found: list[StoredKey] = []
        for path in start.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            key = path.relative_to(self.root).as_posix()
            try:
                validate_key(key)
            except InvalidStorageKeyError:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            found.append(StoredKey(key=key, modified_at=stat.st_mtime, size_bytes=stat.st_size))
        return sorted(found, key=lambda k: k.key)

    def _prune_empty_dirs(self, directory: Path) -> None:
        current = directory
        while current != self.root and current.is_relative_to(self.root):
            try:
                current.rmdir()
            except OSError:
                return  # not empty (or in use): stop pruning
            current = current.parent
