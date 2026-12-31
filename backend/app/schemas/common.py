"""Shared API response shapes."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class ProblemDetail(BaseModel):
    """RFC 9457 problem details as returned by every error response."""

    model_config = ConfigDict(extra="allow")

    type: str = "about:blank"
    title: str
    status: int
    code: str
    detail: str
    instance: str | None = None
    request_id: str | None = None
    errors: list[dict[str, Any]] | None = None


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {"model": ProblemDetail, "description": "Validation error"},
    500: {"model": ProblemDetail, "description": "Internal error"},
}
