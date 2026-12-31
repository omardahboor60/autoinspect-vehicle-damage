"""Session tokens and CSRF tokens.

Design (documented in ``docs/SYSTEM_ARCHITECTURE.md`` §8 / §16):

* **Refresh token**: 256 random bits, sent only in an HttpOnly cookie scoped to
  ``/api/v1/auth``. The database stores only its SHA-256 (``auth_sessions.refresh_token_hash``).
* **Access token**: ``<session-id>.<expiry>`` signed with HMAC-SHA256, valid for 15 minutes,
  sent in an HttpOnly cookie. It is not a bearer JWT: every request still loads the
  ``auth_sessions`` row, so logout and revocation take effect immediately.
* **CSRF token**: HMAC of the session id, returned in response bodies (never in a cookie) and
  required in the ``X-CSRF-Token`` header of every state-changing authenticated request.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import Settings, resolve_backend_path

logger = logging.getLogger("autoinspect.auth")

ACCESS_COOKIE = "autoinspect_access"
REFRESH_COOKIE = "autoinspect_refresh"
CSRF_HEADER = "X-CSRF-Token"
CLIENT_HEADER = "X-Requested-With"


def load_secret_key(settings: Settings) -> bytes:
    """Return the signing key: configured, or generated once and kept in a local file."""
    if settings.secret_key is not None:
        return settings.secret_key.get_secret_value().encode()
    path = resolve_backend_path(settings.secret_key_file)
    if path.is_file():
        value = path.read_text(encoding="utf-8").strip()
        if len(value) >= 32:
            return value.encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(48)
    path.write_text(value, encoding="utf-8")
    logger.warning(
        "generated a new local signing key (development only); set "
        "AUTOINSPECT_SECRET_KEY in production"
    )
    return value.encode()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _sign(key: bytes, purpose: str, message: str) -> str:
    return _b64(hmac.new(key, f"{purpose}|{message}".encode(), hashlib.sha256).digest())


@dataclass(frozen=True, slots=True)
class AccessClaims:
    session_id: uuid.UUID
    expires_at: datetime


def issue_access_token(key: bytes, session_id: uuid.UUID, expires_at: datetime) -> str:
    message = f"{session_id.hex}.{int(expires_at.timestamp())}"
    return f"{message}.{_sign(key, 'access', message)}"


def read_access_token(key: bytes, token: str | None) -> AccessClaims | None:
    """Return the claims of a well-formed, correctly signed token (expiry not checked)."""
    if not token or len(token) > 200:
        return None
    parts = token.split(".")
    if len(parts) != 3:
        return None
    sid, exp, signature = parts
    if not hmac.compare_digest(signature, _sign(key, "access", f"{sid}.{exp}")):
        return None
    try:
        return AccessClaims(uuid.UUID(hex=sid), datetime.fromtimestamp(int(exp), UTC))
    except (ValueError, OverflowError):
        return None


def csrf_token_for(key: bytes, session_id: uuid.UUID) -> str:
    return _sign(key, "csrf", session_id.hex)


def csrf_token_valid(key: bytes, session_id: uuid.UUID, token: str | None) -> bool:
    return bool(token) and hmac.compare_digest(token or "", csrf_token_for(key, session_id))
