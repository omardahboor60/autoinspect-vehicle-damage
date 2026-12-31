"""Analysis worker: a separate process that takes queued runs from the database.

    python -m app.cli worker

Several workers may run. A run belongs to the worker that claimed it for as long as its attempt
number is unchanged; a worker that lost its run cannot write to it any more.
"""

from __future__ import annotations

import io
import logging
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from app import __version__
from app.db.session import transaction
from app.db.types import utcnow
from app.models import InferenceRun, InspectionImage, ModelVersion
from app.models.enums import ImageAnalysisStatus, InferenceRunStatus, ModelTask
from app.models.inference import (
    DamageDetection,
    DamagePartAssociation,
    ImageAnalysis,
    PartSegment,
    RepairCostEstimate,
    SeverityAssessment,
)
from app.pipeline.analyze import analyze_image
from app.pipeline.association import AssociationConfig
from app.pipeline.segmenter import Pixels, Segmenter, SegmenterLoader
from app.pipeline.severity import SeverityConfig
from app.schemas.ai import ImageAnalysisResult, ImageInputMetadata, Instance
from app.services.image_processing import sha256_hex
from app.services.model_registry import RegistryError, load_segmenter
from app.storage import StorageBackend

logger = logging.getLogger("autoinspect.worker")

MAX_ATTEMPTS = 3
# Longer than loading both models and analysing one large photo on a slow computer.
STALE_AFTER = timedelta(minutes=15)


class RunLostError(Exception):
    """The run was deleted or given to another worker."""


class Worker:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        storage: StorageBackend,
        models_dir: Path,
        loader: SegmenterLoader,
    ) -> None:
        self.session_factory = session_factory
        self.storage = storage
        self.models_dir = models_dir
        self.loader = loader
        self._loaded: dict[ModelTask, tuple[uuid.UUID, Segmenter]] = {}

    def run_forever(self, poll_seconds: float = 2.0) -> None:
        while True:
            if not self.run_once():
                time.sleep(poll_seconds)

    def run_once(self) -> bool:
        """Process one run. Returns ``False`` when nothing is waiting."""
        self._recover()
        claimed = self._claim()
        if claimed is None:
            return False
        run_id, attempt = claimed
        logger.info("run %s started (attempt %d)", run_id, attempt)
        try:
            self._process(run_id, attempt)
        except RunLostError:
            logger.warning("run %s was deleted or taken over", run_id)
        except RegistryError as exc:
            logger.error("run %s: %s", run_id, exc)
            self._finish(run_id, attempt, InferenceRunStatus.FAILED, exc.code)
        except Exception:
            logger.exception("run %s failed", run_id)
            self._finish(run_id, attempt, InferenceRunStatus.FAILED, "worker_error")
        except BaseException:  # stopped by the operator: let the next worker continue
            self._finish(run_id, attempt, InferenceRunStatus.QUEUED, None)
            raise
        return True

    # ------------------------------------------------------------------ queue
    def _recover(self) -> None:
        """Runs of a worker that stopped answering go back to the queue, up to the limit."""
        stale = (
            InferenceRun.status == InferenceRunStatus.PROCESSING,
            InferenceRun.heartbeat_at < utcnow() - STALE_AFTER,
        )
        with self.session_factory() as session, transaction(session):
            session.execute(
                update(InferenceRun)
                .where(*stale, InferenceRun.attempt >= MAX_ATTEMPTS)
                .values(
                    status=InferenceRunStatus.FAILED,
                    error_code="worker_lost",
                    finished_at=utcnow(),
                )
            )
            session.execute(
                update(InferenceRun).where(*stale).values(status=InferenceRunStatus.QUEUED)
            )

    def _claim(self) -> tuple[uuid.UUID, int] | None:
        now = utcnow()
        oldest = (
            select(InferenceRun.id)
            .where(InferenceRun.status == InferenceRunStatus.QUEUED)
            .order_by(InferenceRun.created_at)
            .limit(1)
            .scalar_subquery()
        )
        with self.session_factory() as session, transaction(session):
            row = session.execute(
                update(InferenceRun)
                .where(InferenceRun.id == oldest, InferenceRun.status == InferenceRunStatus.QUEUED)
                .values(
                    status=InferenceRunStatus.PROCESSING,
                    attempt=InferenceRun.attempt + 1,
                    claimed_at=now,
                    heartbeat_at=now,
                    started_at=now,
                )
                .returning(InferenceRun.id, InferenceRun.attempt)
            ).first()
        return (row[0], row[1]) if row else None

    def _hold(self, session: Session, run_id: uuid.UUID, attempt: int, **values: Any) -> None:
        """Confirm the claim and refresh the heartbeat; first statement of every write."""
        held = session.execute(
            update(InferenceRun)
            .where(
                InferenceRun.id == run_id,
                InferenceRun.attempt == attempt,
                InferenceRun.status == InferenceRunStatus.PROCESSING,
            )
            .values(heartbeat_at=utcnow(), **values)
            .returning(InferenceRun.id)
        ).first()
        if held is None:
            raise RunLostError

    def _finish(
        self, run_id: uuid.UUID, attempt: int, status: InferenceRunStatus, error: str | None
    ) -> None:
        finished = None if status is InferenceRunStatus.QUEUED else utcnow()
        try:
            with self.session_factory() as session, transaction(session):
                self._hold(
                    session, run_id, attempt, status=status, error_code=error, finished_at=finished
                )
        except RunLostError:
            logger.warning("run %s was deleted or taken over", run_id)
        else:
            logger.info("run %s: %s", run_id, status.value)

    # ------------------------------------------------------------------ work
    def _process(self, run_id: uuid.UUID, attempt: int) -> None:
        with self.session_factory() as session:
            run = session.get(InferenceRun, run_id)
            if run is None:
                raise RunLostError
            part_row = self._version(session, run.part_model_version_id)
            damage_row = self._version(session, run.damage_model_version_id)
            association = severity = None
            if run.association_config_version_id is not None:
                row = self._version(session, run.association_config_version_id)
                association = AssociationConfig.model_validate(row.config)
            if run.severity_config_version_id is not None:
                row = self._version(session, run.severity_config_version_id)
                severity = SeverityConfig.model_validate(
                    {**(row.config or {}), "version_id": row.id}
                )
            inspection_id = run.inspection_id
        logger.info(
            "run %s: inspection %s, parts %s %s, damage %s %s",
            run_id,
            inspection_id,
            part_row.name,
            part_row.version,
            damage_row.name,
            damage_row.version,
        )

        part_model = self._model(part_row)
        damage_model = self._model(damage_row)
        with self.session_factory() as session, transaction(session):
            self._hold(
                session,
                run_id,
                attempt,
                pipeline_code_version=__version__,
                runtime_env=damage_model.runtime,
                run_config={
                    "part_score_threshold": (part_row.config or {})["score_threshold"],
                    "damage_score_threshold": (damage_row.config or {})["score_threshold"],
                },
            )
            # An earlier attempt may have finished some photos; those are kept.
            session.execute(
                delete(ImageAnalysis).where(
                    ImageAnalysis.inference_run_id == run_id,
                    ImageAnalysis.status != ImageAnalysisStatus.PROCESSED,
                )
            )
            done = select(ImageAnalysis.image_id).where(ImageAnalysis.inference_run_id == run_id)
            images = list(
                session.scalars(
                    select(InspectionImage)
                    .where(
                        InspectionImage.inspection_id == inspection_id,
                        InspectionImage.id.not_in(done),
                    )
                    .order_by(InspectionImage.uploaded_at, InspectionImage.id)
                )
            )

        for image in images:
            meta = ImageInputMetadata.model_validate(
                {
                    "image_id": image.id,
                    "width": image.width,
                    "height": image.height,
                    "sha256": image.sha256,
                    "content_type": image.content_type,
                    "declared_view": image.declared_view,
                }
            )
            try:
                pixels = self._pixels(image)
                result = analyze_image(
                    meta, pixels, part_model, damage_model, association, severity
                )
            except Exception as exc:
                logger.exception("photo %s of run %s failed", image.id, run_id)
                code = {KeyError: "image_file_missing", MemoryError: "out_of_memory"}.get(
                    type(exc), "analysis_failed"
                )
                if isinstance(exc, _ImageChangedError):
                    code = "image_changed"
                result = ImageAnalysisResult(
                    image=meta, status=ImageAnalysisStatus.FAILED, error_code=code
                )
            with self.session_factory() as session, transaction(session):
                self._hold(session, run_id, attempt)
                if session.get(InspectionImage, image.id) is not None:  # deleted meanwhile
                    _save(session, run_id, result)

        with self.session_factory() as session:
            outcome = list(
                session.scalars(
                    select(ImageAnalysis.status).where(ImageAnalysis.inference_run_id == run_id)
                )
            )
        if ImageAnalysisStatus.PROCESSED not in outcome:
            self._finish(run_id, attempt, InferenceRunStatus.FAILED, "no_image_processed")
        elif ImageAnalysisStatus.FAILED in outcome:
            self._finish(
                run_id, attempt, InferenceRunStatus.PARTIALLY_COMPLETED, "some_images_failed"
            )
        elif association is None:
            self._finish(
                run_id,
                attempt,
                InferenceRunStatus.PARTIALLY_COMPLETED,
                "association_not_calibrated",
            )
        else:
            self._finish(run_id, attempt, InferenceRunStatus.COMPLETED, None)

    @staticmethod
    def _version(session: Session, version_id: uuid.UUID | None) -> ModelVersion:
        row = session.get(ModelVersion, version_id) if version_id else None
        if row is None:
            raise RegistryError("the run names no model version", "model_unavailable")
        return row

    def _model(self, row: ModelVersion) -> Segmenter:
        cached = self._loaded.get(row.task)
        if cached is None or cached[0] != row.id:
            self._loaded.pop(row.task, None)  # free the old model before loading the new one
            cached = (row.id, load_segmenter(row, self.models_dir, self.loader))
            self._loaded[row.task] = cached
        return cached[1]

    def _pixels(self, image: InspectionImage) -> Pixels:
        data = self.storage.get(image.storage_key)
        if sha256_hex(data) != image.sha256:
            raise _ImageChangedError
        with Image.open(io.BytesIO(data)) as opened:
            return np.array(opened.convert("RGB"))


class _ImageChangedError(Exception):
    """The stored file is not the photo that was uploaded."""


# --------------------------------------------------------------------------- storing
def _columns(instance: Instance) -> dict[str, Any]:
    return {
        "class_index": instance.class_index,
        "class_label": instance.class_label,
        "confidence": instance.confidence,
        "mask_rle": {"size": list(instance.mask.size), "counts": instance.mask.counts},
        "bbox": list(instance.bbox_xywh),
        "area_px": instance.area_px,
    }


def _save(session: Session, run_id: uuid.UUID, result: ImageAnalysisResult) -> None:
    analysis = ImageAnalysis(
        inference_run_id=run_id,
        image_id=result.image.image_id,
        status=result.status,
        error_code=result.error_code,
        timings_ms=dict(result.timings_ms) or None,
        image_sha256=result.image.sha256,
    )
    session.add(analysis)
    parts = [PartSegment(id=uuid.uuid4(), **_columns(p)) for p in result.parts]
    analysis.part_segments = parts
    for finding in result.findings:
        link, severity, cost = finding.association, finding.severity, finding.cost
        detection = DamageDetection(**_columns(finding.damage))
        detection.association = DamagePartAssociation(
            part_segment=None if link.part_ref is None else parts[link.part_ref],
            status=link.status,
            intersection_px=link.intersection_px,
            damage_coverage=link.damage_coverage,
            candidates=[
                {
                    "part_segment_id": str(parts[c.part_ref].id),
                    "part_label": c.part_label,
                    "intersection_px": c.intersection_px,
                    "damage_coverage": c.damage_coverage,
                }
                for c in link.candidates
            ],
            reason=link.reason,
            severity_assessment=SeverityAssessment(
                damage_ratio=severity.damage_ratio,
                severity=severity.severity,
                status=severity.status,
                reason=severity.reason,
                cost_estimate=RepairCostEstimate(status=cost.status, reason=cost.reason),
            ),
        )
        analysis.damage_detections.append(detection)
