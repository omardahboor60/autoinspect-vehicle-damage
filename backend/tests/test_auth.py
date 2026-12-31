"""Authentication: registration, sign-in, sessions, refresh rotation, CSRF and rate limits."""

from __future__ import annotations

import logging
import sqlite3
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.passwords import hash_password, verify_password
from app.core.tokens import ACCESS_COOKIE, REFRESH_COOKIE
from app.db.types import utcnow
from app.main import create_app
from app.models import AuthSession, User
from app.services import auth_service
from tests.conftest import API, CLIENT_HEADERS, DEFAULT_PASSWORD, SignedIn, register


def _login(client: TestClient, email: str, password: str = DEFAULT_PASSWORD) -> Response:
    res: Response = client.post(
        f"{API}/auth/login", json={"email": email, "password": password}, headers=CLIENT_HEADERS
    )
    return res


def _shift_clock(monkeypatch: pytest.MonkeyPatch, delta: timedelta) -> None:
    real_now = utcnow()
    monkeypatch.setattr(auth_service, "utcnow", lambda: real_now + delta)


# ------------------------------------------------------------------ registration
def test_register_creates_user_with_argon2id_hash_and_session(
    make_client: Callable[[], TestClient], session_factory: sessionmaker[Session]
) -> None:
    client = make_client()
    who = register(client, email="New.User@Example.TEST", full_name="  New User ")
    assert who.user["email"] == "new.user@example.test"
    assert who.user["full_name"] == "New User"
    assert who.user["role"] == "user"
    assert "password" not in str(who.user).lower()
    assert who.csrf
    assert client.cookies.get(ACCESS_COOKIE)
    assert client.cookies.get(REFRESH_COOKIE)
    with session_factory() as s:
        user = s.scalars(select(User)).one()
        assert user.password_hash.startswith("$argon2id$")
        assert DEFAULT_PASSWORD not in user.password_hash
        assert verify_password(user.password_hash, DEFAULT_PASSWORD)
        row = s.scalars(select(AuthSession)).one()
        assert row.refresh_token_hash != client.cookies.get(REFRESH_COOKIE)
        assert len(row.refresh_token_hash) == 64


def test_register_while_the_analysis_worker_writes(
    make_client: Callable[[], TestClient],
    migrated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another process writes between the first read and the first write of the request."""
    refused: list[str] = []

    def hash_while_other_writes(password: str) -> str:
        other = sqlite3.connect(str(migrated_settings.sqlite_path), timeout=0)
        try:
            with other:
                other.execute("CREATE TABLE IF NOT EXISTS other_process (n INTEGER)")
        except sqlite3.OperationalError as exc:
            refused.append(str(exc))  # it has to wait for this request, not the other way round
        finally:
            other.close()
        return hash_password(password)

    monkeypatch.setattr(auth_service, "hash_password", hash_while_other_writes)
    register(make_client())
    assert refused == ["database is locked"]


def test_database_errors_do_not_log_personal_data(
    migrated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = create_app(migrated_settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        with app.state.session_factory() as session:
            session.execute(text("DROP TABLE auth_sessions"))
            session.commit()
        monkeypatch.setattr(auth_service, "hash_password", lambda _: "private-hash")
        with caplog.at_level(logging.DEBUG):
            res = client.post(
                f"{API}/auth/register",
                json={
                    "email": "private@example.test",
                    "password": DEFAULT_PASSWORD,
                    "full_name": "Private Name",
                },
                headers={**CLIENT_HEADERS, "User-Agent": "private-browser"},
            )
    assert res.status_code == 500
    assert "auth_sessions" in caplog.text  # the error itself is logged
    assert "private" not in caplog.text.lower()


def test_register_sets_httponly_cookies(make_client: Callable[[], TestClient]) -> None:
    client = make_client()
    res = client.post(
        f"{API}/auth/register",
        json={"email": "c@example.test", "password": DEFAULT_PASSWORD, "full_name": "C User"},
        headers=CLIENT_HEADERS,
    )
    cookies = res.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith(ACCESS_COOKIE))
    refresh = next(c for c in cookies if c.startswith(REFRESH_COOKIE))
    assert "HttpOnly" in access and "Path=/api" in access and "SameSite=lax" in access
    assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh
    assert "SameSite=strict" in refresh
    body = res.json()
    assert REFRESH_COOKIE not in res.text and "access_token" not in body


def test_duplicate_email_is_case_insensitive(make_client: Callable[[], TestClient]) -> None:
    register(make_client(), email="dup@example.test")
    res = make_client().post(
        f"{API}/auth/register",
        json={"email": "DUP@Example.test", "password": DEFAULT_PASSWORD, "full_name": "Dup"},
        headers=CLIENT_HEADERS,
    )
    assert res.status_code == 409
    assert res.json()["code"] == "EMAIL_TAKEN"


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        ("short1!", "at least 10"),
        ("abcdefghijkl", "number or symbol"),
        ("1234567890123", "letter"),
        ("password123", "too common"),
        ("aliceinwonder99", "email"),
        ("x" * 129, "at most 128"),
    ],
)
def test_weak_passwords_rejected(
    make_client: Callable[[], TestClient], password: str, reason: str
) -> None:
    res = make_client().post(
        f"{API}/auth/register",
        json={"email": "alice@example.test", "password": password, "full_name": "Alice"},
        headers=CLIENT_HEADERS,
    )
    assert res.status_code == 422
    assert res.json()["code"] == "WEAK_PASSWORD"
    assert reason in res.json()["detail"]
    assert password not in res.text


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": DEFAULT_PASSWORD, "full_name": "X Y"},
        {"email": "a@example.test", "password": DEFAULT_PASSWORD},
        {
            "email": "a@example.test",
            "password": DEFAULT_PASSWORD,
            "full_name": "Ann",
            "role": "admin",
        },
    ],
)
def test_register_validation_and_no_role_escalation(
    make_client: Callable[[], TestClient], body: dict[str, str]
) -> None:
    res = make_client().post(f"{API}/auth/register", json=body, headers=CLIENT_HEADERS)
    assert res.status_code == 422
    assert res.json()["code"] == "VALIDATION_ERROR"
    assert DEFAULT_PASSWORD not in res.text


# ------------------------------------------------------------------ login / me / logout
def test_login_me_logout(make_client: Callable[[], TestClient]) -> None:
    who = register(make_client(), email="login@example.test")
    client = make_client()
    res = _login(client, "LOGIN@example.test")
    assert res.status_code == 200
    me = client.get(f"{API}/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["id"] == who.user["id"]
    assert me.json()["csrf_token"]

    out = client.post(f"{API}/auth/logout", headers=CLIENT_HEADERS)
    assert out.status_code == 204
    assert client.get(f"{API}/auth/me").status_code == 401
    # The other browser's session is unaffected.
    assert who.client.get(f"{API}/auth/me").status_code == 200


def test_logout_revokes_server_side_session(make_client: Callable[[], TestClient]) -> None:
    client = make_client()
    register(client, email="revoke@example.test")
    stolen_access = client.cookies.get(ACCESS_COOKIE)
    stolen_refresh = client.cookies.get(REFRESH_COOKIE)
    client.post(f"{API}/auth/logout", headers=CLIENT_HEADERS)

    attacker = make_client()
    attacker.cookies.set(ACCESS_COOKIE, stolen_access or "", path="/api")
    assert attacker.get(f"{API}/auth/me").status_code == 401
    attacker.cookies.set(REFRESH_COOKIE, stolen_refresh or "", path="/api/v1/auth")
    assert attacker.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS).status_code == 401


def test_invalid_credentials_are_generic(make_client: Callable[[], TestClient]) -> None:
    register(make_client(), email="known@example.test")
    client = make_client()
    wrong_pw = _login(client, "known@example.test", "Wrong-password-1")
    unknown = _login(client, "unknown@example.test", "Wrong-password-1")
    for res in (wrong_pw, unknown):
        assert res.status_code == 401
        assert res.json()["code"] == "INVALID_CREDENTIALS"
    assert wrong_pw.json()["detail"] == unknown.json()["detail"]
    assert client.cookies.get(ACCESS_COOKIE) is None


def test_inactive_account_rejected(
    make_client: Callable[[], TestClient], session_factory: sessionmaker[Session]
) -> None:
    register(make_client(), email="inactive@example.test")
    with session_factory() as s:
        s.scalars(select(User)).one().is_active = False
        s.commit()
    res = _login(make_client(), "inactive@example.test")
    assert res.status_code == 403
    assert res.json()["code"] == "ACCOUNT_DISABLED"


def test_login_rate_limited_after_repeated_failures(
    make_client: Callable[[], TestClient],
) -> None:
    register(make_client(), email="target@example.test")
    client = make_client()
    for _ in range(5):
        assert _login(client, "target@example.test", "Bad-password-1").status_code == 401
    blocked = _login(client, "target@example.test")  # even the right password is refused
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "TOO_MANY_ATTEMPTS"
    assert int(blocked.headers["retry-after"]) > 0


# ------------------------------------------------------------------ expiry and refresh
def test_expired_access_token_then_refresh(
    alice: SignedIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    _shift_clock(monkeypatch, timedelta(minutes=16))
    res = alice.get("/auth/me")
    assert res.status_code == 401
    assert res.json()["code"] == "SESSION_EXPIRED"

    old_refresh = alice.client.cookies.get(REFRESH_COOKIE)
    refreshed = alice.client.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS)
    assert refreshed.status_code == 200
    assert alice.client.cookies.get(REFRESH_COOKIE) != old_refresh  # rotated
    assert refreshed.json()["csrf_token"] != alice.csrf  # bound to the new session
    assert alice.get("/auth/me").status_code == 200


def test_session_absolute_expiry(alice: SignedIn, monkeypatch: pytest.MonkeyPatch) -> None:
    _shift_clock(monkeypatch, timedelta(days=7, minutes=1))
    assert alice.get("/auth/me").status_code == 401
    res = alice.client.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS)
    assert res.status_code == 401
    assert res.json()["code"] == "SESSION_EXPIRED"


def test_refresh_keeps_absolute_expiry(alice: SignedIn) -> None:
    first = alice.get("/auth/me").json()["session_expires_at"]
    res = alice.client.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS)
    assert datetime.fromisoformat(res.json()["session_expires_at"]) == datetime.fromisoformat(first)


def test_reused_refresh_token_revokes_all_sessions(
    make_client: Callable[[], TestClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    victim = make_client()
    register(victim, email="victim@example.test")
    stolen = victim.cookies.get(REFRESH_COOKIE) or ""
    assert victim.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS).status_code == 200

    # Within the grace window (two tabs racing): refused, but nothing else is revoked.
    racer = make_client()
    racer.cookies.set(REFRESH_COOKIE, stolen, path="/api/v1/auth")
    assert racer.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS).status_code == 401
    assert victim.get(f"{API}/auth/me").status_code == 200

    # Replayed later: treated as theft, every session of the user is revoked.
    _shift_clock(monkeypatch, timedelta(seconds=45))
    attacker = make_client()
    attacker.cookies.set(REFRESH_COOKIE, stolen, path="/api/v1/auth")
    assert attacker.post(f"{API}/auth/refresh", headers=CLIENT_HEADERS).status_code == 401
    monkeypatch.undo()
    assert victim.get(f"{API}/auth/me").status_code == 401


def test_refresh_without_cookie(make_client: Callable[[], TestClient]) -> None:
    res = make_client().post(f"{API}/auth/refresh", headers=CLIENT_HEADERS)
    assert res.status_code == 401


# ------------------------------------------------------------------ CSRF
def test_state_changing_requests_require_csrf_token(alice: SignedIn) -> None:
    body = {"title": "No token"}
    missing = alice.client.post(f"{API}/inspections", json=body)
    wrong = alice.client.post(f"{API}/inspections", json=body, headers={"X-CSRF-Token": "x" * 43})
    for res in (missing, wrong):
        assert res.status_code == 403
        assert res.json()["code"] == "CSRF_FAILED"
    assert alice.post("/inspections", json=body).status_code == 201


def test_csrf_token_of_another_session_is_rejected(alice: SignedIn, bob: SignedIn) -> None:
    res = alice.client.post(
        f"{API}/inspections", json={"title": "x"}, headers={"X-CSRF-Token": bob.csrf}
    )
    assert res.status_code == 403


def test_cross_site_requests_rejected(alice: SignedIn) -> None:
    evil_origin = alice.client.post(
        f"{API}/inspections",
        json={"title": "x"},
        headers={**alice.headers, "Origin": "http://evil.example"},
    )
    cross_site = alice.client.post(
        f"{API}/inspections",
        json={"title": "x"},
        headers={**alice.headers, "Sec-Fetch-Site": "cross-site"},
    )
    for res in (evil_origin, cross_site):
        assert res.status_code == 403
        assert res.json()["code"] == "CSRF_FAILED"
    allowed = alice.client.post(
        f"{API}/inspections",
        json={"title": "x"},
        headers={**alice.headers, "Origin": "http://localhost:3000", "Sec-Fetch-Site": "same-site"},
    )
    assert allowed.status_code == 201


def test_login_requires_client_header(make_client: Callable[[], TestClient]) -> None:
    register(make_client(), email="hdr@example.test")
    res = make_client().post(
        f"{API}/auth/login", json={"email": "hdr@example.test", "password": DEFAULT_PASSWORD}
    )
    assert res.status_code == 403
    assert res.json()["code"] == "CSRF_FAILED"


def test_cors_preflight_allows_auth_headers_for_frontend_only(client: TestClient) -> None:
    ok = client.options(
        f"{API}/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-requested-with,x-csrf-token",
        },
    )
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-credentials"] == "true"
    evil = client.options(
        f"{API}/auth/login",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert evil.status_code == 400


# ------------------------------------------------------------------ account management
def test_profile_update_and_password_change(
    alice: SignedIn, make_client: Callable[[], TestClient]
) -> None:
    other_browser = make_client()
    assert _login(other_browser, alice.user["email"]).status_code == 200

    res = alice.patch("/auth/me", json={"full_name": "Alice Renamed"})
    assert res.status_code == 200 and res.json()["full_name"] == "Alice Renamed"
    assert alice.patch("/auth/me", json={"full_name": "A", "role": "admin"}).status_code == 422

    bad = alice.post(
        "/auth/change-password",
        json={"current_password": "Wrong-pass-1", "new_password": "Another-Pass-77"},
    )
    assert bad.status_code == 401
    ok = alice.post(
        "/auth/change-password",
        json={"current_password": DEFAULT_PASSWORD, "new_password": "Another-Pass-77"},
    )
    assert ok.status_code == 204
    assert alice.get("/auth/me").status_code == 200  # this browser stays signed in
    assert other_browser.get(f"{API}/auth/me").status_code == 401  # others are signed out
    assert _login(make_client(), alice.user["email"], "Another-Pass-77").status_code == 200


def test_logout_all(alice: SignedIn, make_client: Callable[[], TestClient]) -> None:
    other = make_client()
    _login(other, alice.user["email"])
    assert alice.post("/auth/logout-all").status_code == 204
    assert alice.get("/auth/me").status_code == 401
    assert other.get(f"{API}/auth/me").status_code == 401


def test_admin_role_grants_no_access_to_other_users_data(
    alice: SignedIn, bob: SignedIn, session_factory: sessionmaker[Session]
) -> None:
    insp = alice.post("/inspections", json={"title": "Alice's car"}).json()
    with session_factory() as s:
        user = s.get(User, uuid.UUID(bob.user["id"]))
        assert user is not None
        user.role = "admin"  # type: ignore[assignment]
        s.commit()
    assert bob.get("/auth/me").json()["user"]["role"] == "admin"
    assert bob.get(f"/inspections/{insp['id']}").status_code == 404
    assert bob.get("/inspections").json()["total"] == 0
