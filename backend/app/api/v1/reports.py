"""Inspection reports (owner only): create from the latest analysis, list, download as PDF."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CsrfAuth, CurrentAuth, ReportServiceDep
from app.schemas.resources import ReportList, ReportRead

router = APIRouter(prefix="/inspections/{inspection_id}/reports", tags=["reports"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={200: {"model": ReportRead, "description": "Unchanged; the latest report"}},
)
def create_report(
    inspection_id: uuid.UUID, ctx: CsrfAuth, service: ReportServiceDep, response: Response
) -> ReportRead:
    report, created = service.create(ctx.user, inspection_id)
    if not created:
        response.status_code = status.HTTP_200_OK
    return report


@router.get("")
def list_reports(
    inspection_id: uuid.UUID, ctx: CurrentAuth, service: ReportServiceDep
) -> ReportList:
    return service.list(ctx.user, inspection_id)


@router.get(
    "/{report_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def report_pdf(
    inspection_id: uuid.UUID, report_id: uuid.UUID, ctx: CurrentAuth, service: ReportServiceDep
) -> Response:
    file = service.pdf(ctx.user, inspection_id, report_id)
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="{file.filename}"',
        "Vary": "Cookie",
    }
    return Response(content=file.data, media_type="application/pdf", headers=headers)
