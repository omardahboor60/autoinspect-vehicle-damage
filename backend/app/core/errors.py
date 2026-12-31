"""Structured API errors (RFC 9457 Problem Details, ``application/problem+json``).

Clients receive a stable machine-readable ``code``, a short human message and the request ID.
Internal details (stack traces, file paths, SQL) are logged server-side only.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("autoinspect.errors")

PROBLEM_JSON = "application/problem+json"


class AppError(Exception):
    """Base class for expected, client-visible errors."""

    status_code: int = 400
    code: str = "BAD_REQUEST"
    title: str = "Bad request"

    def __init__(self, detail: str | None = None, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.extra = extra or {}


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"
    title = "Resource not found"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"
    title = "Conflict"


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"
    title = "Service unavailable"


class AnalysisUnavailableError(AppError):
    """Raised whenever automated analysis is requested but no validated model is active."""

    status_code = 503
    code = "ANALYSIS_UNAVAILABLE"
    title = "Automated analysis is not available"


# ---------------------------------------------------------------------- auth errors
class UnauthenticatedError(AppError):
    status_code = 401
    code = "UNAUTHENTICATED"
    title = "Authentication required"


class SessionExpiredError(UnauthenticatedError):
    code = "SESSION_EXPIRED"
    title = "Your session has expired"


class InvalidCredentialsError(UnauthenticatedError):
    code = "INVALID_CREDENTIALS"
    title = "Email or password is incorrect"


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"
    title = "Not allowed"


class AccountDisabledError(ForbiddenError):
    code = "ACCOUNT_DISABLED"
    title = "This account is disabled"


class CsrfError(ForbiddenError):
    code = "CSRF_FAILED"
    title = "Request could not be verified"


class EmailTakenError(ConflictError):
    code = "EMAIL_TAKEN"
    title = "An account with this email already exists"


class WeakPasswordError(AppError):
    status_code = 422
    code = "WEAK_PASSWORD"
    title = "Password does not meet the policy"


class TooManyRequestsError(AppError):
    status_code = 429
    code = "TOO_MANY_ATTEMPTS"
    title = "Too many attempts"

    def __init__(self, detail: str | None = None, *, retry_after: int) -> None:
        super().__init__(detail, extra={"retry_after": retry_after})
        self.retry_after = retry_after


# ---------------------------------------------------------------------- resource errors
class InspectionNotEditableError(ConflictError):
    code = "INSPECTION_NOT_EDITABLE"
    title = "Photos can only be changed while the inspection is a draft"


class ImageLimitReachedError(ConflictError):
    code = "IMAGE_LIMIT_REACHED"
    title = "The inspection already has the maximum number of photos"


class InspectionHasNoImagesError(ConflictError):
    code = "INSPECTION_HAS_NO_IMAGES"
    title = "Add at least one photo before marking the inspection as ready"


class InspectionNotReadyError(ConflictError):
    code = "INSPECTION_NOT_READY"
    title = "Mark the inspection as ready before requesting an analysis"


class ReportNotAvailableError(ConflictError):
    code = "REPORT_NOT_AVAILABLE"
    title = "A report needs a finished analysis"


class IdConflictError(ConflictError):
    code = "ID_CONFLICT"
    title = "This identifier is already in use"


# ---------------------------------------------------------------------- image errors
class ImageError(AppError):
    status_code = 422
    code = "IMAGE_INVALID"
    title = "Image rejected"


class FileTooLargeError(ImageError):
    status_code = 413
    code = "FILE_TOO_LARGE"
    title = "File is too large"


class EmptyFileError(ImageError):
    code = "FILE_EMPTY"
    title = "File is empty"


class UnsupportedImageFormatError(ImageError):
    status_code = 415
    code = "IMAGE_UNSUPPORTED_FORMAT"
    title = "Unsupported image format"


class ImageUndecodableError(ImageError):
    code = "IMAGE_UNDECODABLE"
    title = "Image could not be decoded"


class ImageDimensionsError(ImageError):
    code = "IMAGE_DIMENSIONS_OUT_OF_RANGE"
    title = "Image dimensions are out of range"


class ImageTooManyPixelsError(ImageError):
    status_code = 413
    code = "IMAGE_TOO_MANY_PIXELS"
    title = "Image has too many pixels"


class DuplicateImageError(ConflictError):
    code = "IMAGE_DUPLICATE"
    title = "This image is already part of the inspection"


class StorageError(AppError):
    status_code = 500
    code = "STORAGE_ERROR"
    title = "File storage failed"


class InvalidStorageKeyError(AppError):
    status_code = 400
    code = "STORAGE_KEY_INVALID"
    title = "Invalid storage key"


# ---------------------------------------------------------------------- rendering
def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def problem_response(
    request: Request,
    *,
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
        "detail": detail or title,
        "instance": request.url.path,
        "request_id": _request_id(request),
    }
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


async def _app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 - registered for AppError only
    server_side = exc.status_code >= 500 and exc.status_code != 503
    if server_side:
        logger.error("app error %s on %s", exc.code, request.url.path, exc_info=exc)
    response = problem_response(
        request,
        status=exc.status_code,
        code=exc.code,
        title=exc.title,
        # Internal failure messages stay in the server log; clients get the generic title.
        detail=exc.title if server_side else exc.detail,
        extra=exc.extra,
    )
    if isinstance(exc, TooManyRequestsError):
        response.headers["Retry-After"] = str(exc.retry_after)
    if isinstance(exc, UnauthenticatedError):
        response.headers["WWW-Authenticate"] = 'Cookie realm="autoinspect"'
    return response


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    # Echo locations and messages only, never the submitted input values.
    errors = [
        {"loc": list(err.get("loc", ())), "msg": err.get("msg", ""), "type": err.get("type", "")}
        for err in exc.errors()
    ]
    return problem_response(
        request,
        status=422,
        code="VALIDATION_ERROR",
        title="Request validation failed",
        detail="One or more fields are invalid.",
        extra={"errors": errors},
    )


async def _http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = "Error"
    code = {
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
    }.get(exc.status_code, "HTTP_ERROR")
    detail = exc.detail if isinstance(exc.detail, str) and exc.status_code < 500 else phrase
    response = problem_response(
        request, status=exc.status_code, code=code, title=phrase, detail=detail
    )
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "unhandled error on %s (request_id=%s)", request.url.path, _request_id(request)
    )
    return problem_response(
        request,
        status=500,
        code="INTERNAL_ERROR",
        title="Internal server error",
        detail="An unexpected error occurred. Quote the request ID when reporting it.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
