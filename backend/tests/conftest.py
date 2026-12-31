"""Shared fixtures. Every test uses a throw-away SQLite file and storage directory under
pytest's ``tmp_path``; the real ``backend/data`` directory is never touched.
"""

from __future__ import annotations

import io
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, Environment, Settings
from app.db.session import build_engine, build_session_factory
from app.main import create_app
from app.models import Inspection, User
from app.services.image_processing import ImageLimits
from app.storage import LocalFileStorage


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "environment": Environment.TEST,
        "database_url": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        "storage_dir": tmp_path / "uploads",
        "backup_dir": tmp_path / "backups",
        "models_dir": tmp_path / "models",
        "secret_key_file": tmp_path / "secret_key",
        "secret_key": "test-signing-key-" + "x" * 32,
        "cors_origins": ["http://localhost:3000"],
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def alembic_config_for(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def migrated_settings(settings: Settings) -> Settings:
    command.upgrade(alembic_config_for(settings.database_url), "head")
    return settings


@pytest.fixture
def engine(migrated_settings: Settings) -> Iterator[Engine]:
    eng = build_engine(migrated_settings.database_url_resolved)
    yield eng
    eng.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return build_session_factory(engine)


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as s:
        yield s


@pytest.fixture
def storage(tmp_path: Path) -> LocalFileStorage:
    store = LocalFileStorage(tmp_path / "uploads")
    store.ensure_root()
    return store


@pytest.fixture
def client(migrated_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(migrated_settings)) as test_client:
        yield test_client


@pytest.fixture
def limits() -> ImageLimits:
    return ImageLimits(
        max_bytes=5 * 1024 * 1024,
        max_pixels=20_000_000,
        min_side_px=64,
        max_side_px=8000,
        thumbnail_max_side_px=128,
        jpeg_quality=95,
        thumbnail_quality=80,
    )


@pytest.fixture
def inspection(session: Session) -> Inspection:
    """A user and an empty inspection (test data only; no predictions)."""
    user = User(email=f"owner-{uuid.uuid4().hex[:8]}@example.test", password_hash="not-a-hash")
    session.add(user)
    session.flush()
    insp = Inspection(owner_user_id=user.id, title="Test inspection")
    session.add(insp)
    session.commit()
    return insp


API = "/api/v1"
CLIENT_HEADERS = {"X-Requested-With": "fetch"}
DEFAULT_PASSWORD = "Correct-Horse-42"


@pytest.fixture
def app(migrated_settings: Settings) -> FastAPI:
    return create_app(migrated_settings)


@pytest.fixture
def make_client(app: FastAPI) -> Iterator[Callable[[], TestClient]]:
    """Factory for independent browsers (separate cookie jars) on the same app and DB."""
    clients: list[TestClient] = []

    def factory() -> TestClient:
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


@dataclass
class SignedIn:
    client: TestClient
    user: dict[str, Any]
    csrf: str

    @property
    def headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf}

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.client.post(API + path, headers=self.headers, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.client.patch(API + path, headers=self.headers, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Any:
        return self.client.request("DELETE", API + path, headers=self.headers, **kwargs)

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.client.get(API + path, **kwargs)


def register(
    client: TestClient,
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    full_name: str = "Test User",
) -> SignedIn:
    email = email or f"user-{uuid.uuid4().hex[:10]}@example.test"
    res = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
        headers=CLIENT_HEADERS,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    return SignedIn(client=client, user=body["user"], csrf=body["csrf_token"])


@pytest.fixture
def alice(make_client: Callable[[], TestClient]) -> SignedIn:
    return register(make_client(), full_name="Alice Example")


@pytest.fixture
def bob(make_client: Callable[[], TestClient]) -> SignedIn:
    return register(make_client(), full_name="Bob Example")


def upload(
    who: SignedIn, inspection_id: str, data: bytes, name: str = "car.jpg", **form: str
) -> Any:
    return who.post(
        f"/inspections/{inspection_id}/images",
        files={"file": (name, data, "application/octet-stream")},
        data=form,
    )


def image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (320, 240),
    color: tuple[int, int, int] = (40, 90, 160),
    mode: str = "RGB",
    **save_kwargs: object,
) -> bytes:
    img = Image.new(mode, size, color if mode == "RGB" else (*color, 128))
    buffer = io.BytesIO()
    img.save(buffer, fmt, **save_kwargs)
    return buffer.getvalue()


# Default photo size for API tests (the real minimum shorter side is 256 px).
PHOTO = (400, 300)
