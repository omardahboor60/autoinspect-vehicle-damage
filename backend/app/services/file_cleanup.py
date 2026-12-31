"""Removing stored files after database deletions, and finding files left behind.

Deletion order everywhere: database rows first (committed), files second. If a file cannot be
removed (e.g. locked by antivirus or a sync client), the database is already consistent and
the file becomes an *orphan*: a valid storage key that no ``inspection_images`` row refers
to. ``find_orphans`` reports such files and ``python -m app.cli storage orphans --delete``
removes them. Only valid application keys are ever considered, and recent files are skipped
so an upload that is still being written is never touched.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.errors import StorageError
from app.repositories import InspectionImageRepository
from app.storage import StorageBackend, StoredKey

logger = logging.getLogger("autoinspect.storage")


@dataclass(frozen=True, slots=True)
class PurgeResult:
    removed: int
    failed: tuple[str, ...]


def purge_keys(storage: StorageBackend, keys: Iterable[str]) -> PurgeResult:
    removed = 0
    failed: list[str] = []
    for key in dict.fromkeys(keys):  # de-duplicate, keep order
        try:
            storage.delete(key)
            removed += 1
        except StorageError:
            logger.warning("could not delete stored object %s; left for orphan cleanup", key)
            failed.append(key)
    return PurgeResult(removed=removed, failed=tuple(failed))


def find_orphans(
    session: Session, storage: StorageBackend, *, min_age_seconds: int, now: float | None = None
) -> list[StoredKey]:
    referenced = InspectionImageRepository(session).all_storage_keys()
    cutoff = (now if now is not None else time.time()) - min_age_seconds
    return [
        item
        for item in storage.list_keys("inspections/")
        if item.key not in referenced and item.modified_at <= cutoff
    ]
