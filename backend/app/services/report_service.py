"""Create, list and download inspection reports (owner only).

A report is a fixed copy of one finished analysis. The PDF is drawn from that copy when it is
downloaded; no PDF file is stored, so nothing is left behind when a photo is deleted.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ReportNotAvailableError
from app.db.types import utcnow
from app.models import Inspection, InspectionImage, InspectionReport, User, Vehicle
from app.models.enums import InferenceRunStatus
from app.schemas.ai import ReportImageSection, ReportSnapshot
from app.schemas.resources import ReportList, ReportRead
from app.services.analysis_service import AnalysisService
from app.services.report_pdf import render_pdf
from app.storage import StorageBackend

TEMPLATE_VERSION = "2"
FINISHED = (InferenceRunStatus.COMPLETED, InferenceRunStatus.PARTIALLY_COMPLETED)
DISCLAIMERS = [
    "This report is a preliminary, AI-supported assessment of visible exterior damage. It is not "
    "a professional inspection, a repair quotation or an insurance decision.",
    "Only the photos were examined. Hidden mechanical, electrical or structural damage cannot be "
    "seen, and its absence is not confirmed.",
    "The results say nothing about whether the vehicle is safe to drive.",
    "Results are listed per photo. The same damage can appear in several photos, so no total is "
    "given.",
]


@dataclass(frozen=True, slots=True)
class PdfFile:
    data: bytes
    filename: str


def _vehicle_text(vehicle: Vehicle | None) -> str | None:
    if vehicle is None:
        return None
    values = (vehicle.year, vehicle.make, vehicle.model, vehicle.body_type)
    return " ".join(str(v) for v in values if v) or vehicle.nickname


def _read(row: InspectionReport) -> ReportRead:
    return ReportRead(
        id=row.id,
        inspection_id=row.inspection_id,
        inference_run_id=row.inference_run_id,
        version=row.version,
        generated_at=row.generated_at,
        pdf_url=f"/api/v1/inspections/{row.inspection_id}/reports/{row.id}/pdf",
    )


class ReportService:
    def __init__(self, session: Session, storage: StorageBackend) -> None:
        self.db = session
        self.storage = storage
        self.analysis = AnalysisService(session)

    def _snapshot(self, owner: User, inspection: Inspection) -> ReportSnapshot:
        results = self.analysis.results(owner, inspection.id)
        run = results.run
        if run is None or run.status not in FINISHED:
            raise ReportNotAvailableError()
        names = {
            i.id: i.original_filename
            for i in self.db.scalars(
                select(InspectionImage).where(InspectionImage.inspection_id == inspection.id)
            )
        }
        vehicle = self.db.get(Vehicle, inspection.vehicle_id) if inspection.vehicle_id else None
        return ReportSnapshot(
            inspection_id=inspection.id,
            inspection_title=inspection.title,
            inspection_created_at=inspection.created_at,
            vehicle=_vehicle_text(vehicle),
            notes=inspection.notes,
            inference_run_id=run.id,
            template_version=TEMPLATE_VERSION,
            generated_at=utcnow(),
            images=[
                ReportImageSection(
                    image_id=i.image.image_id,
                    image_sha256=i.image.sha256,
                    filename=names[i.image.image_id],
                    analysis_status=i.status,
                    error_code=i.error_code,
                    parts=i.parts,
                    findings=i.findings,
                )
                for i in results.images
            ],
            score_thresholds=results.score_thresholds,
            model_versions=results.model_versions,
            disclaimers=DISCLAIMERS,
        )

    def create(self, owner: User, inspection_id: uuid.UUID) -> tuple[ReportRead, bool]:
        """A new version, or the latest one when nothing changed since it was made."""
        inspection = self.analysis.owned(owner, inspection_id)
        snapshot = self._snapshot(owner, inspection).model_dump(mode="json")
        latest = self.db.scalars(
            select(InspectionReport)
            .where(InspectionReport.inspection_id == inspection.id)
            .order_by(InspectionReport.version.desc())
            .limit(1)
        ).first()
        if latest is not None and {**latest.snapshot, "generated_at": None} == {
            **snapshot,
            "generated_at": None,
        }:
            return _read(latest), False
        row = InspectionReport(
            inspection_id=inspection.id,
            inference_run_id=uuid.UUID(snapshot["inference_run_id"]),
            version=latest.version + 1 if latest else 1,
            template_version=TEMPLATE_VERSION,
            snapshot=snapshot,
            generated_by_user_id=owner.id,
        )
        self.db.add(row)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("The report was just created by another request.") from exc
        return _read(row), True

    def list(self, owner: User, inspection_id: uuid.UUID) -> ReportList:
        inspection = self.analysis.owned(owner, inspection_id)
        rows = self.db.scalars(
            select(InspectionReport)
            .where(InspectionReport.inspection_id == inspection.id)
            .order_by(InspectionReport.version.desc())
        ).all()
        return ReportList(items=[_read(r) for r in rows], total=len(rows))

    def pdf(self, owner: User, inspection_id: uuid.UUID, report_id: uuid.UUID) -> PdfFile:
        inspection = self.analysis.owned(owner, inspection_id)
        row = self.db.scalars(
            select(InspectionReport).where(
                InspectionReport.id == report_id,
                InspectionReport.inspection_id == inspection.id,
            )
        ).first()
        if row is None:
            raise NotFoundError("Report not found.")

        def load(section: ReportImageSection) -> bytes | None:
            image = self.db.get(InspectionImage, section.image_id)
            if image is None or image.sha256 != section.image_sha256:
                return None
            try:
                return self.storage.get(image.storage_key)
            except KeyError:
                return None

        data = render_pdf(ReportSnapshot.model_validate(row.snapshot), row.version, load)
        name = f"autoinspect-report-{str(inspection.id)[:8]}-v{row.version}.pdf"
        return PdfFile(data, name)
