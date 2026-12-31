"""Security helpers shared across layers.

Request IDs, filename sanitising, HTTP security headers and the first CSRF layer (Origin /
Sec-Fetch-Site checks). Password hashing lives in ``app.core.passwords`` and sessions in
``app.core.tokens``; nothing in this module grants access.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
import uuid
from collections.abc import Awaitable, Callable
from urllib.parse import quote

from fastapi import Request, Response

access_logger = logging.getLogger("autoinspect.http")

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_FILENAME_UNSAFE_RE = re.compile(r"[^\w.\- ()]+", flags=re.UNICODE)
MAX_FILENAME_LENGTH = 200

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def normalize_request_id(value: str | None) -> str:
    """Accept a well-formed incoming request ID, otherwise generate a new one."""
    if value and _REQUEST_ID_RE.fullmatch(value):
        return value
    return uuid.uuid4().hex


def sanitize_filename(name: str | None, *, fallback: str = "image") -> str:
    """Return a display-only filename with no path components or control characters.

    The result is stored as metadata only. Storage keys never use user-supplied names.
    """
    if not name:
        return fallback
    # Drop any directory component (both separators, regardless of OS).
    base = name.replace("\\", "/").rsplit("/", 1)[-1]
    base = unicodedata.normalize("NFKC", base)
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] != "C")
    base = _FILENAME_UNSAFE_RE.sub("_", base).strip(" ._")
    if not base:
        return fallback
    if len(base) > MAX_FILENAME_LENGTH:
        stem, dot, ext = base.rpartition(".")
        if dot and 0 < len(ext) <= 10:
            base = stem[: MAX_FILENAME_LENGTH - len(ext) - 1] + "." + ext
        else:
            base = base[:MAX_FILENAME_LENGTH]
    return base


UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
# Multipart framing overhead allowed on top of the configured maximum image size.
UPLOAD_OVERHEAD_BYTES = 256 * 1024


def origin_rejection(request: Request, allowed_origins: list[str]) -> str | None:
    """CSRF layer 1 for every state-changing request: refuse requests that a browser marks
    as coming from another site, or whose ``Origin`` is not explicitly allowed.

    Requests without ``Origin`` and ``Sec-Fetch-Site`` (non-browser clients such as tests or
    curl) pass this layer; they still need the session-bound CSRF token (layer 2) to change
    private data, and browsers always send ``Origin`` on cross-origin POST/PATCH/DELETE.
    """
    if request.method not in UNSAFE_METHODS:
        return None
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        return "Cross-site requests are not allowed."
    origin = request.headers.get("origin")
    if origin is not None and origin not in allowed_origins:
        return "Requests from this origin are not allowed."
    return None


def body_too_large(request: Request, max_upload_bytes: int) -> bool:
    if request.method not in UNSAFE_METHODS:
        return False
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        return False
    return int(length) > max_upload_bytes + UPLOAD_OVERHEAD_BYTES


async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Attach a request ID and baseline security headers to every response; reject
    cross-site state-changing requests and oversized bodies before any handler runs.

    One log line per request: the path holds the inspection ID; query values (search text) are
    left out, and quoting keeps a crafted path on one line."""
    from app.core.errors import problem_response  # local import: errors imports nothing here

    request_id = normalize_request_id(request.headers.get(REQUEST_ID_HEADER))
    request.state.request_id = request_id
    started = time.perf_counter()
    settings = getattr(request.app.state, "settings", None)
    response: Response | None = None
    if settings is not None and request.url.path.startswith("/api/"):
        reason = origin_rejection(request, settings.cors_origins)
        if reason:
            response = problem_response(
                request,
                status=403,
                code="CSRF_FAILED",
                title="Request could not be verified",
                detail=reason,
            )
        elif body_too_large(request, settings.max_upload_bytes):
            response = problem_response(
                request,
                status=413,
                code="FILE_TOO_LARGE",
                title="File is too large",
                detail="The request body exceeds the upload limit.",
            )
    if response is None:
        response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    access_logger.info(
        "%s %s %d %.0fms request_id=%s",
        request.method,
        quote(request.url.path),
        response.status_code,
        (time.perf_counter() - started) * 1000,
        request_id,
    )
    return response
