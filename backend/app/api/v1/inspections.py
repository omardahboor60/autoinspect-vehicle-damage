"""Inspections of the signed-in user (create, list, read, update, delete)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CsrfAuth, CurrentAuth, InspectionServiceDep
from app.models.enums import InspectionStatus
from app.repositories import InspectionSort
from app.schemas.resources import (
    DeletionReport,
    InspectionCreate,
    InspectionPage,
    InspectionRead,
    InspectionStats,
    InspectionUpdate,
)

router = APIRouter(prefix="/inspections", tags=["inspections"])


@router.post("", response_model=InspectionRead, status_code=status.HTTP_201_CREATED)
def create_inspection(
    body: InspectionCreate, ctx: CsrfAuth, service: InspectionServiceDep, response: Response
) -> InspectionRead:
    inspection, created = service.create_inspection(ctx.user, body)
    if not created:
        response.status_code = status.HTTP_200_OK  # idempotent retry with the same id
    return inspection


@router.get("", response_model=InspectionPage)
def list_inspections(
    ctx: CurrentAuth,
    service: InspectionServiceDep,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status_filter: Annotated[InspectionStatus | None, Query(alias="status")] = None,
    sort: InspectionSort = InspectionSort.NEWEST,
) -> InspectionPage:
    return service.list_inspections(
        ctx.user, page=page, page_size=page_size, query=q, status=status_filter, sort=sort
    )


@router.get("/stats", response_model=InspectionStats, summary="Counts for the dashboard")
def inspection_stats(ctx: CurrentAuth, service: InspectionServiceDep) -> InspectionStats:
    return service.stats(ctx.user)


@router.get("/{inspection_id}", response_model=InspectionRead)
def get_inspection(
    inspection_id: uuid.UUID, ctx: CurrentAuth, service: InspectionServiceDep
) -> InspectionRead:
    return service.get_inspection(ctx.user, inspection_id)


@router.patch("/{inspection_id}", response_model=InspectionRead)
def update_inspection(
    inspection_id: uuid.UUID, body: InspectionUpdate, ctx: CsrfAuth, service: InspectionServiceDep
) -> InspectionRead:
    return service.update_inspection(ctx.user, inspection_id, body)


@router.delete(
    "/{inspection_id}",
    response_model=DeletionReport,
    summary="Delete an inspection, its photos and any derived records",
)
def delete_inspection(
    inspection_id: uuid.UUID, ctx: CsrfAuth, service: InspectionServiceDep
) -> DeletionReport:
    return service.delete_inspection(ctx.user, inspection_id)
