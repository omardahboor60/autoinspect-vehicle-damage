"""Registration, sign-in, session refresh/rotation, sign-out and account management.

Session model (see ``app.core.tokens``): one ``auth_sessions`` row per signed-in browser.
Refresh rotates the row (old row revoked, new row created with the same absolute expiry), so a
stolen refresh token stops working as soon as the legitimate browser refreshes. Presenting an
already-rotated token outside a short grace window is treated as token theft and revokes every
session of that user.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AccountDisabledError,
    EmailTakenError,
    InvalidCredentialsError,
    SessionExpiredError,
    TooManyRequestsError,
    UnauthenticatedError,
)
from app.core.passwords import hash_password, needs_rehash, validate_password, verify_password
from app.core.rate_limit import SlidingWindowLimiter
from app.core.tokens import (
    csrf_token_for,
    hash_refresh_token,
    issue_access_token,
    new_refresh_token,
    read_access_token,
)
from app.db.types import utcnow
from app.models import AuthSession, User
from app.models.enums import UserRole
from app.repositories import AuthSessionRepository, UserRepository
from app.schemas.resources import LoginRequest, RegisterRequest

logger = logging.getLogger("autoinspect.auth")

# Two browser tabs may refresh with the same token at the same moment; the loser of that race
# must not be mistaken for a replayed (stolen) token.
ROTATION_GRACE = timedelta(seconds=30)


@dataclass(frozen=True, slots=True)
class IssuedSession:
    session_id: uuid.UUID
    access_token: str
    refresh_token: str
    csrf_token: str
    access_expires_at: datetime
    session_expires_at: datetime


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: User
    session: AuthSession
    csrf_token: str
    access_expires_at: datetime


@dataclass(slots=True)
class AuthLimiters:
    login_email: SlidingWindowLimiter
    login_ip: SlidingWindowLimiter
    register_ip: SlidingWindowLimiter

    @classmethod
    def from_settings(cls, settings: Settings) -> AuthLimiters:
        window = settings.login_failure_window_seconds
        return cls(
            login_email=SlidingWindowLimiter(settings.login_max_failures_per_email, window),
            login_ip=SlidingWindowLimiter(settings.login_max_failures_per_ip, window),
            register_ip=SlidingWindowLimiter(
                settings.register_max_per_ip, settings.register_window_seconds
            ),
        )


class AuthService:
    def __init__(
        self, session: Session, settings: Settings, key: bytes, limiters: AuthLimiters
    ) -> None:
        self.db = session
        self.settings = settings
        self.key = key
        self.limiters = limiters
        self.users = UserRepository(session)
        self.sessions = AuthSessionRepository(session)

    # ------------------------------------------------------------------ helpers
    def _issue(self, user: User, *, expires_at: datetime, user_agent: str | None) -> IssuedSession:
        now = utcnow()
        refresh = new_refresh_token()
        row = self.sessions.add(
            AuthSession(
                user_id=user.id,
                refresh_token_hash=hash_refresh_token(refresh),
                expires_at=expires_at,
                user_agent=(user_agent or "")[:512] or None,
            )
        )
        access_exp = min(
            now + timedelta(seconds=self.settings.access_token_ttl_seconds), expires_at
        )
        return IssuedSession(
            session_id=row.id,
            access_token=issue_access_token(self.key, row.id, access_exp),
            refresh_token=refresh,
            csrf_token=csrf_token_for(self.key, row.id),
            access_expires_at=access_exp,
            session_expires_at=expires_at,
        )

    def _new_session(self, user: User, user_agent: str | None) -> IssuedSession:
        expires = utcnow() + timedelta(seconds=self.settings.session_ttl_seconds)
        return self._issue(user, expires_at=expires, user_agent=user_agent)

    # ------------------------------------------------------------------ register / login
    def register(
        self, req: RegisterRequest, *, client_ip: str, user_agent: str | None
    ) -> tuple[User, IssuedSession]:
        ip_key = f"register:{client_ip}"
        if wait := self.limiters.register_ip.retry_after(ip_key):
            raise TooManyRequestsError(
                "Too many accounts were created from this network. Try again later.",
                retry_after=wait,
            )
        validate_password(req.password, email=req.email)
        if self.users.get_by_email(req.email) is not None:
            raise EmailTakenError()
        user = User(
            email=req.email,
            password_hash=hash_password(req.password),
            full_name=req.full_name,
            role=UserRole.USER,  # never client-controlled
            is_active=True,
            last_login_at=utcnow(),
        )
        try:
            with self.db.begin_nested():
                self.users.add(user)
        except IntegrityError as exc:  # concurrent registration with the same email
            raise EmailTakenError() from exc
        issued = self._new_session(user, user_agent)
        self.db.commit()
        self.limiters.register_ip.hit(ip_key)
        logger.info("user registered id=%s", user.id)
        return user, issued

    def login(
        self, req: LoginRequest, *, client_ip: str, user_agent: str | None
    ) -> tuple[User, IssuedSession]:
        email_key, ip_key = f"login:{req.email}", f"login-ip:{client_ip}"
        wait = max(
            self.limiters.login_email.retry_after(email_key),
            self.limiters.login_ip.retry_after(ip_key),
        )
        if wait:
            raise TooManyRequestsError(
                "Too many failed sign-in attempts. Wait a few minutes and try again.",
                retry_after=wait,
            )
        user = self.users.get_by_email(req.email)
        # Always run one Argon2 verification so timing does not reveal unknown emails.
        ok = verify_password(user.password_hash if user else None, req.password)
        if user is None or not ok:
            self.limiters.login_email.hit(email_key)
            self.limiters.login_ip.hit(ip_key)
            raise InvalidCredentialsError()
        if not user.is_active:
            raise AccountDisabledError()
        self.limiters.login_email.reset(email_key)
        if needs_rehash(user.password_hash):
            user.password_hash = hash_password(req.password)
        user.last_login_at = utcnow()
        issued = self._new_session(user, user_agent)
        self.db.commit()
        return user, issued

    # ------------------------------------------------------------------ refresh / authenticate
    def refresh(
        self, refresh_token: str | None, *, user_agent: str | None
    ) -> tuple[User, IssuedSession]:
        if not refresh_token or len(refresh_token) > 200:
            raise UnauthenticatedError("Sign in to continue.")
        now = utcnow()
        row = self.sessions.get_by_token_hash(hash_refresh_token(refresh_token))
        if row is None:
            raise UnauthenticatedError("Sign in to continue.")
        if row.revoked_at is not None:
            if now - row.revoked_at > ROTATION_GRACE:
                revoked = self.sessions.revoke_all_for_user(row.user_id, now)
                self.db.commit()
                logger.warning(
                    "rotated refresh token reused; revoked %s session(s) of user %s",
                    revoked,
                    row.user_id,
                )
            raise SessionExpiredError("Your session has ended. Sign in again.")
        if row.expires_at <= now:
            raise SessionExpiredError("Your session has expired. Sign in again.")
        user = self.users.get(row.user_id)
        if user is None or not user.is_active:
            raise UnauthenticatedError("Sign in to continue.")
        row.revoked_at = now
        issued = self._issue(user, expires_at=row.expires_at, user_agent=user_agent)
        self.db.commit()
        return user, issued

    def authenticate(self, access_token: str | None) -> AuthContext:
        claims = read_access_token(self.key, access_token)
        if claims is None:
            raise UnauthenticatedError("Sign in to continue.")
        now = utcnow()
        if claims.expires_at <= now:
            raise SessionExpiredError("Your session needs to be refreshed.")
        row = self.sessions.get(claims.session_id)
        if row is None or row.revoked_at is not None or row.expires_at <= now:
            raise SessionExpiredError("Your session has ended. Sign in again.")
        user = self.users.get(row.user_id)
        if user is None or not user.is_active:
            raise UnauthenticatedError("Sign in to continue.")
        return AuthContext(
            user=user,
            session=row,
            csrf_token=csrf_token_for(self.key, row.id),
            access_expires_at=claims.expires_at,
        )

    # ------------------------------------------------------------------ logout
    def logout(self, access_token: str | None, refresh_token: str | None) -> None:
        """Revoke the session identified by either cookie. Idempotent."""
        now = utcnow()
        row: AuthSession | None = None
        claims = read_access_token(self.key, access_token)
        if claims is not None:
            row = self.sessions.get(claims.session_id)
        if row is None and refresh_token:
            row = self.sessions.get_by_token_hash(hash_refresh_token(refresh_token))
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
            self.db.commit()

    def logout_all(self, ctx: AuthContext) -> int:
        count = self.sessions.revoke_all_for_user(ctx.user.id, utcnow())
        self.db.commit()
        return count

    # ------------------------------------------------------------------ account
    def update_profile(self, ctx: AuthContext, full_name: str) -> User:
        ctx.user.full_name = full_name
        self.db.commit()
        return ctx.user

    def change_password(self, ctx: AuthContext, current: str, new: str) -> None:
        if not verify_password(ctx.user.password_hash, current):
            raise InvalidCredentialsError("The current password is incorrect.")
        validate_password(new, email=ctx.user.email)
        ctx.user.password_hash = hash_password(new)
        # Sign out every other browser; keep the one that made the change.
        self.sessions.revoke_all_for_user(ctx.user.id, utcnow(), except_id=ctx.session.id)
        self.db.commit()

    def verify_for_deletion(self, ctx: AuthContext, password: str) -> None:
        if not verify_password(ctx.user.password_hash, password):
            raise InvalidCredentialsError("The password is incorrect.")
