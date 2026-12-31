"""Public-safe system status: feature availability and AI pipeline stage status."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import SystemStatusDep
from app.schemas.system import SystemStatusResponse

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/status", response_model=SystemStatusResponse, summary="System and pipeline status")
def system_status(service: SystemStatusDep) -> SystemStatusResponse:
    """Reports what is implemented and which pipeline stages have an active, registered
    model. Without an active model a stage is reported as unavailable; nothing is simulated.
    """
    return service.status()
