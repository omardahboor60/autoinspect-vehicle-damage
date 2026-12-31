"""Request an analysis and read its stored results. Always scoped to the owner.

The API only writes the queue entry; ``app.worker`` does the work in another process.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AnalysisUnavailableError, InspectionNotReadyError, NotFoundError
from app.models import InferenceRun, Inspection, ModelVersion, User
from app.models.enums import InferenceRunStatus, InspectionStatus, ModelTask
from app.models.inference import (
    DamageDetection,
    DamagePartAssociation,
    ImageAnalysis,
    PartSegment,
    SeverityAssessment,
)
from app.repositories import InspectionRepository, SystemRepository
from app.schemas.ai import (
    AnalysisResults,
    Association,
    AssociationCandidate,
    CostResult,
    DamageInstance,
    Finding,
    ImageAnalysisResult,
    ImageInputMetadata,
    InferenceRunSummary,
    ModelVersionInfo,
    PartInstance,
    SeverityResult,
)

UNFINISHED = (InferenceRunStatus.QUEUED, InferenceRunStatus.PROCESSING)


def latest_run(session: Session, inspection_id: uuid.UUID) -> InferenceRun | None:
    return session.scalars(
        select(InferenceRun)
        .where(InferenceRun.inspection_id == inspection_id)
        .order_by(InferenceRun.created_at.desc(), InferenceRun.id)
        .limit(1)
    ).first()


def version_info(row: ModelVersion) -> ModelVersionInfo:
    return ModelVersionInfo(
        task=row.task,
        name=row.name,
        version=row.version,
        framework=row.framework,
        artifact_sha256=row.artifact_sha256,
        class_map={int(k): str(v) for k, v in (row.class_map or {}).items()} or None,
        metrics_source=row.eval_report_uri,
    )


def run_summary(run: InferenceRun) -> InferenceRunSummary:
    return InferenceRunSummary(
        id=run.id,
        inspection_id=run.inspection_id,
        status=run.status,
        created_at=run.created_at,
        finished_at=run.finished_at,
        error_code=run.error_code,
    )


class AnalysisService:
    def __init__(self, session: Session) -> None:
        self.db = session

    def owned(self, owner: User, inspection_id: uuid.UUID) -> Inspection:
        inspection = InspectionRepository(self.db).get_owned(owner.id, inspection_id)
        if inspection is None:
            raise NotFoundError("Inspection not found.")
        return inspection

    def request(self, owner: User, inspection_id: uuid.UUID) -> InferenceRunSummary:
        """Queue a run with the versions active now. A run that is not finished is returned."""
        inspection = self.owned(owner, inspection_id)
        active = SystemRepository(self.db).active_model_versions()
        parts = active.get(ModelTask.PART_SEGMENTATION)
        damages = active.get(ModelTask.DAMAGE_SEGMENTATION)
        if parts is None or damages is None:
            raise AnalysisUnavailableError(
                "Automated damage analysis is not available yet. Your inspection and photographs "
                "have been saved successfully."
            )
        run = latest_run(self.db, inspection.id)
        if run is not None and run.status in UNFINISHED:
            return run_summary(run)
        if inspection.status is not InspectionStatus.READY:
            raise InspectionNotReadyError()
        association = active.get(ModelTask.ASSOCIATION_CONFIG)
        severity = active.get(ModelTask.SEVERITY_CONFIG)
        run = InferenceRun(
            inspection_id=inspection.id,
            triggered_by_user_id=owner.id,
            part_model_version_id=parts.id,
            damage_model_version_id=damages.id,
            association_config_version_id=association.id if association else None,
            severity_config_version_id=severity.id if severity else None,
        )
        self.db.add(run)
        self.db.commit()
        return run_summary(run)

    def results(self, owner: User, inspection_id: uuid.UUID) -> AnalysisResults:
        """The latest run. ``run`` is null while no analysis was requested."""
        inspection = self.owned(owner, inspection_id)
        run = latest_run(self.db, inspection.id)
        if run is None:
            return AnalysisResults(run=None)
        version_ids = [
            run.part_model_version_id,
            run.damage_model_version_id,
            run.association_config_version_id,
            run.severity_config_version_id,
        ]
        versions = [self.db.get(ModelVersion, v) for v in version_ids if v is not None]
        findings = (
            selectinload(ImageAnalysis.damage_detections)
            .selectinload(DamageDetection.association)
            .selectinload(DamagePartAssociation.severity_assessment)
            .selectinload(SeverityAssessment.cost_estimate)
        )
        analyses = self.db.scalars(
            select(ImageAnalysis)
            .where(ImageAnalysis.inference_run_id == run.id)
            .options(
                selectinload(ImageAnalysis.image),
                selectinload(ImageAnalysis.part_segments),
                findings,
            )
        ).all()
        ordered = sorted(analyses, key=lambda a: (a.image.uploaded_at, a.image_id))
        return AnalysisResults(
            run=run_summary(run),
            score_thresholds=run.run_config or {},
            model_versions=[version_info(v) for v in versions if v is not None],
            images=[_image_result(a, run) for a in ordered],
        )


def _instance(row: PartSegment | DamageDetection) -> dict[str, object]:
    return {
        "class_index": row.class_index,
        "class_label": row.class_label,
        "confidence": row.confidence,
        "mask": row.mask_rle,
        "bbox_xywh": row.bbox,
        "area_px": row.area_px,
    }


def _image_result(analysis: ImageAnalysis, run: InferenceRun) -> ImageAnalysisResult:
    image = analysis.image
    parts = sorted(analysis.part_segments, key=lambda p: (-p.confidence, p.id))
    refs = {p.id: i for i, p in enumerate(parts)}
    damages = sorted(analysis.damage_detections, key=lambda d: (-d.confidence, d.id))
    return ImageAnalysisResult(
        image=ImageInputMetadata.model_validate(
            {
                "image_id": image.id,
                "width": image.width,
                "height": image.height,
                "sha256": analysis.image_sha256,
                "content_type": image.content_type,
                "declared_view": image.declared_view,
            }
        ),
        status=analysis.status,
        parts=[PartInstance.model_validate(_instance(p)) for p in parts],
        findings=[_finding(i, d, refs, run) for i, d in enumerate(damages)],
        error_code=analysis.error_code,
        timings_ms=analysis.timings_ms or {},
    )


def _finding(
    ref: int, damage: DamageDetection, refs: dict[uuid.UUID, int], run: InferenceRun
) -> Finding:
    link = damage.association
    severity = link.severity_assessment if link else None
    cost = severity.cost_estimate if severity else None
    if link is None or severity is None or cost is None:
        raise ValueError("a stored damage lacks one of its stages")
    return Finding(
        damage=DamageInstance.model_validate(_instance(damage)),
        association=Association(
            damage_ref=ref,
            status=link.status,
            part_ref=refs[link.part_segment_id] if link.part_segment_id else None,
            intersection_px=link.intersection_px,
            damage_coverage=link.damage_coverage,
            candidates=[
                AssociationCandidate(
                    part_ref=refs[uuid.UUID(c["part_segment_id"])],
                    part_label=c["part_label"],
                    intersection_px=c["intersection_px"],
                    damage_coverage=c["damage_coverage"],
                )
                for c in link.candidates
            ],
            reason=link.reason,
        ),
        severity=SeverityResult(
            status=severity.status,
            damage_ratio=severity.damage_ratio,
            severity=severity.severity,
            severity_config_version_id=(
                run.severity_config_version_id if severity.severity else None
            ),
            reason=severity.reason,
        ),
        cost=CostResult(status=cost.status, reason=cost.reason),
    )
