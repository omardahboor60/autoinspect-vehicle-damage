"""Liveness and readiness probes."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.deps import SystemStatusDep
from app.schemas.system import HealthResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthResponse, summary="Liveness probe")
def health(service: SystemStatusDep) -> HealthResponse:
    """The process is up and serving requests. Does not touch the database."""
    return service.health()


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    responses={503: {"model": ReadinessResponse, "description": "A dependency is not ready"}},
)
def ready(service: SystemStatusDep) -> ReadinessResponse | JSONResponse:
    """Database reachable, schema at the latest migration, image storage writable."""
    result = service.readiness()
    if result.status != "ready":
        return JSONResponse(result.model_dump(mode="json"), status_code=503)
    return result
