"""Configuration validation and path resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import BACKEND_DIR, Environment, Settings


def _settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_defaults_resolve_relative_to_backend_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("AUTOINSPECT_DATABASE_URL", raising=False)
    monkeypatch.delenv("AUTOINSPECT_STORAGE_DIR", raising=False)
    monkeypatch.chdir(tmp_path)  # a different working directory must not matter
    settings = _settings()
    assert settings.sqlite_path == (BACKEND_DIR / "data" / "autoinspect.db").resolve()
    assert settings.storage_path == (BACKEND_DIR / "data" / "uploads").resolve()


def test_absolute_sqlite_path_is_kept(tmp_path: Path) -> None:
    target = tmp_path / "x.db"
    settings = _settings(database_url=f"sqlite:///{target.as_posix()}")
    assert settings.sqlite_path == target


def test_memory_database_has_no_path() -> None:
    assert _settings(database_url="sqlite://").sqlite_path is None


def test_env_var_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTOINSPECT_CORS_ORIGINS", "http://localhost:3000, http://127.0.0.1:3000")
    monkeypatch.setenv("AUTOINSPECT_MAX_UPLOAD_BYTES", "2048")
    settings = _settings()
    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert settings.max_upload_bytes == 2048


@pytest.mark.parametrize(
    "origins",
    [["*"], ["http://*.example.com"], ["localhost:3000"], ["http://localhost:3000/app"]],
)
def test_rejects_unsafe_cors_origins(origins: list[str]) -> None:
    with pytest.raises(ValidationError):
        _settings(cors_origins=origins)


def test_rejects_unsupported_database() -> None:
    with pytest.raises(ValidationError):
        _settings(database_url="mysql://user@localhost/db")
    with pytest.raises(ValidationError):
        _settings(database_url="not a url")


def test_rejects_inconsistent_image_limits() -> None:
    with pytest.raises(ValidationError):
        _settings(min_image_side_px=2000, max_image_side_px=1000)
    with pytest.raises(ValidationError):
        _settings(max_upload_bytes=10)


def test_production_requires_https_origins() -> None:
    with pytest.raises(ValidationError):
        _settings(environment=Environment.PRODUCTION, cors_origins=["http://example.com"])
    key = "k" * 40
    ok = _settings(
        environment=Environment.PRODUCTION, cors_origins=["https://example.com"], secret_key=key
    )
    assert ok.cors_origins == ["https://example.com"]
    assert ok.secure_cookies is True


def test_production_requires_secret_key_and_secure_cookies() -> None:
    https = ["https://example.com"]
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        _settings(environment=Environment.PRODUCTION, cors_origins=https)
    with pytest.raises(ValidationError, match="secure"):
        _settings(
            environment=Environment.PRODUCTION,
            cors_origins=https,
            secret_key="k" * 40,
            cookie_secure=False,
        )
    with pytest.raises(ValidationError, match="32"):
        _settings(secret_key="short")
    assert _settings().secure_cookies is False


def test_absolute_backup_dir_is_kept(tmp_path: Path) -> None:
    assert _settings(backup_dir=tmp_path / "bk").backup_path == tmp_path / "bk"


def test_settings_are_immutable() -> None:
    settings = _settings()
    with pytest.raises(ValidationError):
        settings.max_upload_bytes = 1  # type: ignore[misc]
