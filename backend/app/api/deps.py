"""FastAPI dependencies: settings, DB sessions, storage, services and authentication.

Everything is read from ``app.state`` (set up in ``create_app``), so tests can build an app
with their own settings, database and temporary storage directory.

Authentication dependencies:

* ``CurrentAuth`` - a valid, non-revoked session from the ``autoinspect_access`` cookie
  (401 otherwise). Use for read-only routes.
* ``CsrfAuth``    - the same, plus a valid ``X-CSRF-Token`` header bound to that session
  (403 otherwise). Use for every POST/PUT/PATCH/DELETE on private resources.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import CsrfError
from app.core.tokens import (
    ACCESS_COOKIE,
    CLIENT_HEADER,
    CSRF_HEADER,
    csrf_token_valid,
    load_secret_key,
)
from app.db.session import writing_engine
from app.services.analysis_service import AnalysisService
from app.services.auth_service import AuthContext, AuthLimiters, AuthService
from app.services.image_processing import ImageLimits
from app.services.inspection_service import InspectionService
from app.services.report_service import ReportService
from app.services.system_status import SystemStatusService
from app.storage import StorageBackend


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_session_factory(request: Request) -> sessionmaker[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    return factory


def get_db(
    request: Request,
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Iterator[Session]:
    """One session per request. Services commit explicitly; anything else is rolled back."""
    reading = request.method in ("GET", "HEAD", "OPTIONS")
    session = factory() if reading else factory(bind=writing_engine(request.app.state.engine))
    try:
        yield session
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def get_storage(request: Request) -> StorageBackend:
    storage: StorageBackend = request.app.state.storage
    return storage


def get_image_limits(settings: Annotated[Settings, Depends(get_settings_dep)]) -> ImageLimits:
    return ImageLimits.from_settings(settings)


def get_system_status_service(
    settings: Annotated[Settings, Depends(get_settings_dep)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    storage: Annotated[StorageBackend, Depends(get_storage)],
) -> SystemStatusService:
    return SystemStatusService(settings, factory, storage)


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbSession = Annotated[Session, Depends(get_db)]
StorageDep = Annotated[StorageBackend, Depends(get_storage)]
SystemStatusDep = Annotated[SystemStatusService, Depends(get_system_status_service)]


# --------------------------------------------------------------------------- auth
_key_lock = threading.Lock()


def get_signing_key(request: Request) -> bytes:
    key: bytes | None = request.app.state.secret_key
    if key is None:
        with _key_lock:
            key = request.app.state.secret_key
            if key is None:
                key = load_secret_key(request.app.state.settings)
                request.app.state.secret_key = key
    return key


def get_auth_service(request: Request, db: DbSession, settings: SettingsDep) -> AuthService:
    key = get_signing_key(request)
    limiters: AuthLimiters = request.app.state.auth_limiters
    return AuthService(db, settings, key, limiters)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


session_cookie = APIKeyCookie(
    name=ACCESS_COOKIE,
    scheme_name="Session",
    description="HttpOnly cookie set by register, login and refresh.",
    auto_error=False,  # AuthService answers with the project's own 401 body
)


def get_current_auth(
    auth: AuthServiceDep, token: Annotated[str | None, Security(session_cookie)]
) -> AuthContext:
    return auth.authenticate(token)


CurrentAuth = Annotated[AuthContext, Depends(get_current_auth)]


def require_csrf(request: Request, ctx: CurrentAuth) -> AuthContext:
    key = get_signing_key(request)
    if not csrf_token_valid(key, ctx.session.id, request.headers.get(CSRF_HEADER)):
        raise CsrfError("Missing or invalid CSRF token. Reload the page and try again.")
    return ctx


CsrfAuth = Annotated[AuthContext, Depends(require_csrf)]


def require_client_header(request: Request) -> None:
    """Pre-session endpoints (register, login, refresh, logout) cannot carry a session-bound
    CSRF token. They require a custom header instead: a browser only sends it cross-origin
    after a CORS preflight, which is refused for origins that are not explicitly allowed."""
    if not request.headers.get(CLIENT_HEADER):
        raise CsrfError("Missing client header.")


ClientHeader = Depends(require_client_header)


def get_inspection_service(
    db: DbSession,
    storage: StorageDep,
    settings: SettingsDep,
    limits: Annotated[ImageLimits, Depends(get_image_limits)],
) -> InspectionService:
    return InspectionService(db, storage, limits, max_images=settings.max_images_per_inspection)


InspectionServiceDep = Annotated[InspectionService, Depends(get_inspection_service)]


def get_analysis_service(db: DbSession) -> AnalysisService:
    return AnalysisService(db)


AnalysisServiceDep = Annotated[AnalysisService, Depends(get_analysis_service)]


def get_report_service(db: DbSession, storage: StorageDep) -> ReportService:
    return ReportService(db, storage)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]
