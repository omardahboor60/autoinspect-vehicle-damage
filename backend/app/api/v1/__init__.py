"""Version 1 of the REST API, mounted at ``/api/v1``."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    health,
    images,
    inference,
    inspections,
    reports,
    results,
    system,
    vehicles,
)
from app.schemas.common import ERROR_RESPONSES

api_router = APIRouter(responses=ERROR_RESPONSES)

# Public
api_router.include_router(health.router)
api_router.include_router(system.router)

# Authentication and private, owner-scoped resources (Step 3)
api_router.include_router(auth.router)
api_router.include_router(vehicles.router)
api_router.include_router(inspections.router)
api_router.include_router(images.router)
api_router.include_router(inference.router)
api_router.include_router(results.router)
api_router.include_router(reports.router)
