"""Stored results of the latest analysis (owner only). Only the worker writes them."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import AnalysisServiceDep, CurrentAuth
from app.schemas.ai import AnalysisResults

router = APIRouter(prefix="/inspections", tags=["results"])


@router.get("/{inspection_id}/results", summary="Results of the latest analysis")
def analysis_results(
    inspection_id: uuid.UUID, ctx: CurrentAuth, service: AnalysisServiceDep
) -> AnalysisResults:
    return service.results(ctx.user, inspection_id)
