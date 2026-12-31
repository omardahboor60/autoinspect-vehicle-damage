"""Health, readiness and system-status responses (public-safe: no paths, no secrets)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from app.schemas.ai import PipelineStage
from app.schemas.common import ApiModel


class HealthResponse(ApiModel):
    status: Literal["ok"]
    service: str
    version: str
    time: datetime


class CheckStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"


class ReadinessCheck(ApiModel):
    name: Literal["database", "migrations", "storage"]
    status: CheckStatus
    detail: str


class ReadinessResponse(ApiModel):
    status: Literal["ready", "not_ready"]
    checks: list[ReadinessCheck]


class FeatureState(StrEnum):
    AVAILABLE = "available"
    NOT_IMPLEMENTED = "not_implemented"
    INTERNAL_ONLY = "internal_only"
    UNAVAILABLE = "unavailable"


class FeatureStatus(ApiModel):
    key: Literal[
        "authentication",
        "inspection_management",
        "image_upload",
        "image_processing",
        "automated_analysis",
        "reports",
    ]
    state: FeatureState
    detail: str


class DatabaseStatus(ApiModel):
    dialect: str
    reachable: bool
    migration_revision: str | None
    migration_head: str | None
    up_to_date: bool


class StorageStatus(ApiModel):
    backend: str
    writable: bool


class QueueStatus(ApiModel):
    """Waiting analyses. A growing age of the oldest one means that no worker is running."""

    waiting: int
    processing: int
    oldest_waiting_since: datetime | None


class SystemStatusResponse(ApiModel):
    service: str
    version: str
    api_version: Literal["v1"]
    environment: str
    time: datetime
    database: DatabaseStatus
    storage: StorageStatus
    queue: QueueStatus | None  # null when the database cannot be read
    features: list[FeatureStatus]
    pipeline: list[PipelineStage]
    notice: str
