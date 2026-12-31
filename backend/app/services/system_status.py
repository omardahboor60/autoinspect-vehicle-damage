"""Health, readiness and system-status logic.

Readiness never creates the database: if the SQLite file is missing the service reports
"run migrations" instead of opening (and thereby creating) an empty file.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from functools import lru_cache

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session, sessionmaker

from app import __version__
from app.core.config import BACKEND_DIR, Settings
from app.models import ModelVersion
from app.models.enums import InferenceRunStatus, ModelTask
from app.repositories import SystemRepository
from app.schemas.ai import PipelineStage, StageStatus
from app.schemas.system import (
    CheckStatus,
    DatabaseStatus,
    FeatureState,
    FeatureStatus,
    HealthResponse,
    QueueStatus,
    ReadinessCheck,
    ReadinessResponse,
    StorageStatus,
    SystemStatusResponse,
)
from app.services.analysis_service import version_info
from app.storage import StorageBackend

logger = logging.getLogger("autoinspect.system")

NOTICE = (
    "Research prototype. No trained model is connected unless a pipeline stage reports "
    "'available'. The API never returns simulated predictions, severity categories or costs."
)


@lru_cache
def migration_head() -> str | None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return ScriptDirectory.from_config(config).get_current_head()


class SystemStatusService:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        storage: StorageBackend,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.storage = storage

    # ------------------------------------------------------------------ liveness
    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok", service=self.settings.app_name, version=__version__, time=_now()
        )

    # ------------------------------------------------------------------ readiness
    def _database_state(self) -> tuple[bool, str | None, dict[ModelTask, ModelVersion]]:
        sqlite_path = self.settings.sqlite_path
        if sqlite_path is not None and not sqlite_path.is_file():
            return False, None, {}
        try:
            with self.session_factory() as session:
                repo = SystemRepository(session)
                repo.ping()
                revision = repo.current_migration_revision()
                active = repo.active_model_versions() if revision else {}
                session.expunge_all()  # keep the loaded versions readable after the rollback
                session.rollback()
                return True, revision, active
        except Exception as exc:
            logger.warning("database check failed: %s", exc.__class__.__name__)
            return False, None, {}

    def readiness(self) -> ReadinessResponse:
        reachable, revision, _ = self._database_state()
        head = migration_head()
        storage_ok = self.storage.health_check()
        checks = [
            ReadinessCheck(
                name="database",
                status=CheckStatus.OK if reachable else CheckStatus.FAILED,
                detail="Database reachable." if reachable else _db_hint(self.settings),
            ),
            ReadinessCheck(
                name="migrations",
                status=CheckStatus.OK if reachable and revision == head else CheckStatus.FAILED,
                detail=(
                    "Schema is at the latest migration."
                    if reachable and revision == head
                    else "Schema is not at the latest migration. Run: alembic upgrade head"
                ),
            ),
            ReadinessCheck(
                name="storage",
                status=CheckStatus.OK if storage_ok else CheckStatus.FAILED,
                detail="Image storage is writable."
                if storage_ok
                else "Image storage is not writable.",
            ),
        ]
        ready = all(c.status is CheckStatus.OK for c in checks)
        return ReadinessResponse(status="ready" if ready else "not_ready", checks=checks)

    # ------------------------------------------------------------------ status
    def _queue(self) -> QueueStatus | None:
        try:
            with self.session_factory() as session:
                queue = SystemRepository(session).queue()
        except Exception as exc:
            logger.warning("queue check failed: %s", exc.__class__.__name__)
            return None
        waiting, oldest = queue.get(InferenceRunStatus.QUEUED, (0, None))
        processing, _ = queue.get(InferenceRunStatus.PROCESSING, (0, None))
        return QueueStatus(waiting=waiting, processing=processing, oldest_waiting_since=oldest)

    def status(self) -> SystemStatusResponse:
        reachable, revision, active = self._database_state()
        head = migration_head()
        return SystemStatusResponse(
            service=self.settings.app_name,
            version=__version__,
            api_version="v1",
            environment=self.settings.environment.value,
            time=_now(),
            database=DatabaseStatus(
                dialect=self.settings.database_url_resolved.get_backend_name(),
                reachable=reachable,
                migration_revision=revision,
                migration_head=head,
                up_to_date=reachable and revision == head,
            ),
            storage=StorageStatus(backend=self.storage.name, writable=self.storage.health_check()),
            queue=self._queue() if reachable and revision == head else None,
            features=_features(active),
            pipeline=build_pipeline_status(active),
            notice=NOTICE,
        )


def _now() -> datetime:
    return datetime.now(UTC)


def _db_hint(settings: Settings) -> str:
    if settings.sqlite_path is not None and not settings.sqlite_path.is_file():
        return "Database not initialised. Run: alembic upgrade head"
    return "Database is not reachable."


def _features(active: dict[ModelTask, ModelVersion]) -> list[FeatureStatus]:
    analysis = {ModelTask.PART_SEGMENTATION, ModelTask.DAMAGE_SEGMENTATION} <= active.keys()
    return [
        FeatureStatus(
            key="authentication",
            state=FeatureState.AVAILABLE,
            detail="Email and password accounts with secure, revocable cookie sessions.",
        ),
        FeatureStatus(
            key="inspection_management",
            state=FeatureState.AVAILABLE,
            detail="Vehicles and inspections are saved per account and visible only to the owner.",
        ),
        FeatureStatus(
            key="image_upload",
            state=FeatureState.AVAILABLE,
            detail="JPEG, PNG and WebP photos are validated, cleaned and stored privately.",
        ),
        FeatureStatus(
            key="image_processing",
            state=FeatureState.AVAILABLE,
            detail="Validation, EXIF/GPS removal, thumbnails and duplicate checks run on upload.",
        ),
        FeatureStatus(
            key="automated_analysis",
            state=FeatureState.AVAILABLE if analysis else FeatureState.UNAVAILABLE,
            detail="Part and damage models are active. Requests are queued for the worker."
            if analysis
            else "Trained part and damage models are not both active. No predictions are produced.",
        ),
        FeatureStatus(
            key="reports",
            state=FeatureState.AVAILABLE,
            detail="A PDF report can be created from every finished analysis.",
        ),
    ]


def build_pipeline_status(active: dict[ModelTask, ModelVersion]) -> list[PipelineStage]:
    """Derive each stage's status from active registry entries only."""

    def stage(
        key: str, label: str, task: ModelTask, missing: StageStatus, missing_detail: str
    ) -> PipelineStage:
        mv = active.get(task)
        if mv is None:
            return PipelineStage.model_validate(
                {"key": key, "label": label, "status": missing, "detail": missing_detail}
            )
        return PipelineStage.model_validate(
            {
                "key": key,
                "label": label,
                "status": StageStatus.AVAILABLE,
                "model_version": version_info(mv),
                "detail": f"Active version {mv.name} {mv.version}.",
            }
        )

    return [
        stage(
            "part_segmentation",
            "Vehicle-part segmentation",
            ModelTask.PART_SEGMENTATION,
            StageStatus.MODEL_UNAVAILABLE,
            "No trained part-segmentation model is active.",
        ),
        stage(
            "damage_segmentation",
            "Damage detection and segmentation",
            ModelTask.DAMAGE_SEGMENTATION,
            StageStatus.MODEL_UNAVAILABLE,
            "No trained damage model is active.",
        ),
        stage(
            "association",
            "Damage-to-part association",
            ModelTask.ASSOCIATION_CONFIG,
            StageStatus.NOT_CALIBRATED,
            "Association parameters have not been chosen experimentally yet.",
        ),
        stage(
            "severity",
            "Severity",
            ModelTask.SEVERITY_CONFIG,
            StageStatus.NOT_CALIBRATED,
            "No severity rule is active. Only the damage ratio |D ∩ P| / |P| is measured, so no "
            "Minor/Moderate/Severe category is assigned.",
        ),
        stage(
            "repair_cost",
            "Repair-cost estimation",
            ModelTask.COST_REGRESSION,
            StageStatus.MODEL_UNAVAILABLE,
            "No trained cost model is active. No prices are shown.",
        ),
        PipelineStage(
            key="report",
            label="Structured report",
            status=StageStatus.AVAILABLE,
            detail="Created on request from a finished analysis.",
        ),
    ]
