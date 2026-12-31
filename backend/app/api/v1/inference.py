"""Request an automated analysis.

While no trained part and damage models are active, a request returns 503
``ANALYSIS_UNAVAILABLE`` after the ownership check and nothing is queued. Otherwise a run is
queued for the worker (``app.worker``); this process never runs a model.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import AnalysisServiceDep, CsrfAuth
from app.schemas.ai import InferenceRunSummary
from app.schemas.common import ProblemDetail

router = APIRouter(prefix="/inspections", tags=["analysis"])


@router.post(
    "/{inspection_id}/analysis",
    status_code=status.HTTP_202_ACCEPTED,
    responses={503: {"model": ProblemDetail, "description": "Analysis is not available"}},
    summary="Request automated damage analysis",
)
def request_analysis(
    inspection_id: uuid.UUID, ctx: CsrfAuth, service: AnalysisServiceDep
) -> InferenceRunSummary:
    return service.request(ctx.user, inspection_id)
