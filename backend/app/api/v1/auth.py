"""Authentication: register, sign in, refresh, sign out and account management.

Cookies (all HttpOnly; ``Secure`` in production):

* ``autoinspect_access``  - signed session reference, 15 min, ``Path=/api``, ``SameSite=Lax``
* ``autoinspect_refresh`` - random rotating token, up to 7 days, ``Path=/api/v1/auth``,
  ``SameSite=Strict``

Tokens are never returned in response bodies and must never be stored in localStorage or
sessionStorage. The body only carries the user and a session-bound ``csrf_token``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response, status

from app.api.deps import (
    AuthServiceDep,
    ClientHeader,
    CsrfAuth,
    CurrentAuth,
    InspectionServiceDep,
    SettingsDep,
    StorageDep,
)
from app.core.config import Settings
from app.core.tokens import ACCESS_COOKIE, REFRESH_COOKIE
from app.db.types import utcnow
from app.models import User
from app.repositories import UserRepository
from app.schemas.resources import (
    AccountDeleteRequest,
    DeletionReport,
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdate,
    RegisterRequest,
    SessionResponse,
    UserRead,
)
from app.services.auth_service import AuthContext, IssuedSession
from app.services.file_cleanup import purge_keys

router = APIRouter(prefix="/auth", tags=["auth"])

ACCESS_PATH = "/api"
REFRESH_PATH = "/api/v1/auth"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _set_cookies(response: Response, issued: IssuedSession, settings: Settings) -> None:
    now = utcnow()
    response.set_cookie(
        ACCESS_COOKIE,
        issued.access_token,
        max_age=max(1, int((issued.access_expires_at - now).total_seconds())),
        path=ACCESS_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        issued.refresh_token,
        max_age=max(1, int((issued.session_expires_at - now).total_seconds())),
        path=REFRESH_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
    )


def _clear_cookies(response: Response, settings: Settings) -> None:
    cookies: tuple[tuple[str, str, Literal["lax", "strict"]], ...] = (
        (ACCESS_COOKIE, ACCESS_PATH, "lax"),
        (REFRESH_COOKIE, REFRESH_PATH, "strict"),
    )
    for name, path, samesite in cookies:
        response.delete_cookie(
            name, path=path, httponly=True, secure=settings.secure_cookies, samesite=samesite
        )


def _session_body(
    user: User, csrf_token: str, access_expires_at: datetime, session_expires_at: datetime
) -> SessionResponse:
    return SessionResponse(
        user=UserRead.model_validate(user),
        csrf_token=csrf_token,
        access_expires_at=access_expires_at,
        session_expires_at=session_expires_at,
    )


def _issued_body(user: User, issued: IssuedSession) -> SessionResponse:
    return _session_body(
        user, issued.csrf_token, issued.access_expires_at, issued.session_expires_at
    )


def _ctx_body(ctx: AuthContext) -> SessionResponse:
    return _session_body(ctx.user, ctx.csrf_token, ctx.access_expires_at, ctx.session.expires_at)


@router.post(
    "/register",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[ClientHeader],
    summary="Create an account and sign in",
)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> SessionResponse:
    user, issued = auth.register(
        body, client_ip=_client_ip(request), user_agent=request.headers.get("user-agent")
    )
    _set_cookies(response, issued, settings)
    return _issued_body(user, issued)


@router.post(
    "/login", response_model=SessionResponse, dependencies=[ClientHeader], summary="Sign in"
)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    auth: AuthServiceDep,
    settings: SettingsDep,
) -> SessionResponse:
    user, issued = auth.login(
        body, client_ip=_client_ip(request), user_agent=request.headers.get("user-agent")
    )
    _set_cookies(response, issued, settings)
    return _issued_body(user, issued)


@router.post(
    "/refresh",
    response_model=SessionResponse,
    dependencies=[ClientHeader],
    summary="Rotate the refresh token and issue a new access token",
)
def refresh(
    request: Request, response: Response, auth: AuthServiceDep, settings: SettingsDep
) -> SessionResponse:
    user, issued = auth.refresh(
        request.cookies.get(REFRESH_COOKIE), user_agent=request.headers.get("user-agent")
    )
    _set_cookies(response, issued, settings)
    return _issued_body(user, issued)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[ClientHeader],
    summary="Sign out (revokes the server-side session)",
)
def logout(request: Request, auth: AuthServiceDep, settings: SettingsDep) -> Response:
    auth.logout(request.cookies.get(ACCESS_COOKIE), request.cookies.get(REFRESH_COOKIE))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_cookies(response, settings)
    return response


@router.get("/me", response_model=SessionResponse, summary="Current user and CSRF token")
def me(ctx: CurrentAuth) -> SessionResponse:
    return _ctx_body(ctx)


@router.patch("/me", response_model=UserRead, summary="Update the profile")
def update_me(body: ProfileUpdate, ctx: CsrfAuth, auth: AuthServiceDep) -> UserRead:
    return UserRead.model_validate(auth.update_profile(ctx, body.full_name))


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the password and sign out other sessions",
)
def change_password(body: PasswordChangeRequest, ctx: CsrfAuth, auth: AuthServiceDep) -> Response:
    auth.change_password(ctx, body.current_password, body.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/logout-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Sign out of every session, including this one",
)
def logout_all(ctx: CsrfAuth, auth: AuthServiceDep, settings: SettingsDep) -> Response:
    auth.logout_all(ctx)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_cookies(response, settings)
    return response


@router.delete(
    "/me",
    response_model=DeletionReport,
    summary="Delete the account with all vehicles, inspections and photos",
)
def delete_me(
    body: AccountDeleteRequest,
    ctx: CsrfAuth,
    auth: AuthServiceDep,
    inspections: InspectionServiceDep,
    storage: StorageDep,
    settings: SettingsDep,
    response: Response,
) -> DeletionReport:
    auth.verify_for_deletion(ctx, body.password)
    user_id = ctx.user.id
    keys = inspections.delete_all_for_owner(ctx.user)
    UserRepository(auth.db).delete(ctx.user)  # sessions, vehicles, inspections cascade
    auth.db.commit()
    result = purge_keys(storage, keys)
    _clear_cookies(response, settings)
    return DeletionReport(
        id=user_id, removed_files=result.removed, pending_cleanup_files=len(result.failed)
    )
