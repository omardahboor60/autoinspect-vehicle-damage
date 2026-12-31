"""Saved vehicles of the signed-in user. Licence plates and VINs are never collected."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CsrfAuth, CurrentAuth, InspectionServiceDep
from app.schemas.resources import VehicleCreate, VehicleList, VehicleRead, VehicleUpdate

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("", response_model=VehicleRead, status_code=status.HTTP_201_CREATED)
def create_vehicle(
    body: VehicleCreate, ctx: CsrfAuth, service: InspectionServiceDep, response: Response
) -> VehicleRead:
    vehicle, created = service.create_vehicle(ctx.user, body)
    if not created:
        response.status_code = status.HTTP_200_OK  # idempotent retry with the same id
    return vehicle


@router.get("", response_model=VehicleList)
def list_vehicles(ctx: CurrentAuth, service: InspectionServiceDep) -> VehicleList:
    items = service.list_vehicles(ctx.user)
    return VehicleList(items=items, total=len(items))


@router.get("/{vehicle_id}", response_model=VehicleRead)
def get_vehicle(
    vehicle_id: uuid.UUID, ctx: CurrentAuth, service: InspectionServiceDep
) -> VehicleRead:
    return service.get_vehicle(ctx.user, vehicle_id)


@router.patch("/{vehicle_id}", response_model=VehicleRead)
def update_vehicle(
    vehicle_id: uuid.UUID, body: VehicleUpdate, ctx: CsrfAuth, service: InspectionServiceDep
) -> VehicleRead:
    return service.update_vehicle(ctx.user, vehicle_id, body)


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved vehicle (its inspections are kept and unlinked)",
)
def delete_vehicle(vehicle_id: uuid.UUID, ctx: CsrfAuth, service: InspectionServiceDep) -> Response:
    service.delete_vehicle(ctx.user, vehicle_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
