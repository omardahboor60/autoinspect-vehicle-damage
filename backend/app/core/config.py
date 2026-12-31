"""Application configuration loaded from environment variables (prefix ``AUTOINSPECT_``).

Relative paths (SQLite database file, upload directory) are resolved against the backend
directory, so behaviour does not depend on the terminal's current working directory.
"""

from __future__ import annotations

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
"""Absolute path of the ``backend/`` directory."""

MiB = 1024 * 1024


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


def resolve_backend_path(value: Path) -> Path:
    """Resolve ``value`` against the backend directory when it is relative."""
    return value if value.is_absolute() else (BACKEND_DIR / value).resolve()


class Settings(BaseSettings):
    """Typed settings. Every field can be overridden by ``AUTOINSPECT_<FIELD_NAME>``."""

    model_config = SettingsConfigDict(
        env_prefix="AUTOINSPECT_",
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # ------------------------------------------------------------------ general
    environment: Environment = Environment.DEVELOPMENT
    app_name: str = "AutoInspect AI API"
    log_level: str = Field(default="INFO", pattern=r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL)$")
    docs_enabled: bool = True

    # ------------------------------------------------------------------ database
    database_url: str = "sqlite:///./data/autoinspect.db"

    # ------------------------------------------------------------------ CORS
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # ------------------------------------------------------------------ image storage
    storage_dir: Path = Path("./data/uploads")
    max_upload_bytes: int = Field(default=15 * MiB, ge=1024, le=100 * MiB)
    max_image_pixels: int = Field(default=40_000_000, ge=65_536, le=200_000_000)
    min_image_side_px: int = Field(default=256, ge=1, le=4096)
    max_image_side_px: int = Field(default=12_000, ge=256, le=30_000)
    thumbnail_max_side_px: int = Field(default=480, ge=64, le=2048)
    jpeg_quality: int = Field(default=95, ge=60, le=100)
    thumbnail_quality: int = Field(default=82, ge=40, le=100)

    max_images_per_inspection: int = Field(default=20, ge=1, le=200)

    # ------------------------------------------------------------------ backups / maintenance
    # SQLite backups written before downgrades. Relative paths resolve against backend/.
    backup_dir: Path = Path("./data/backups")
    # Stored files without a database row are only treated as orphans after this age, so an
    # upload that is still in progress is never removed by the maintenance command.
    orphan_min_age_seconds: int = Field(default=3600, ge=60)

    # ------------------------------------------------------------------ authentication
    # Signs access tokens and CSRF tokens. If unset outside production, a random key is
    # generated once and kept in ``secret_key_file`` (git-ignored). Production must set it.
    secret_key: SecretStr | None = None
    secret_key_file: Path = Path("./data/.secret_key")
    access_token_ttl_seconds: int = Field(default=15 * 60, ge=60, le=24 * 3600)
    # Absolute session lifetime from sign-in; refresh rotation never extends it.
    session_ttl_seconds: int = Field(default=7 * 24 * 3600, ge=3600, le=90 * 24 * 3600)
    # ``None`` means: secure cookies in production, plain cookies on http://localhost.
    cookie_secure: bool | None = None
    login_max_failures_per_email: int = Field(default=5, ge=1, le=100)
    login_max_failures_per_ip: int = Field(default=20, ge=1, le=1000)
    login_failure_window_seconds: int = Field(default=15 * 60, ge=10, le=24 * 3600)
    register_max_per_ip: int = Field(default=10, ge=1, le=1000)
    register_window_seconds: int = Field(default=3600, ge=10, le=24 * 3600)

    # ------------------------------------------------------------------ trained models
    # Registered model files and reports, stored under their hash (see `app.cli models`).
    models_dir: Path = Path("./data/models")

    # ------------------------------------------------------------------ research datasets
    # Read-only references for future ML work. The API never reads, copies or modifies them.
    car_parts_dataset_dir: Path | None = None
    vehide_dataset_dir: Path | None = None

    # ------------------------------------------------------------------ validators
    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _validate_origins(cls, origins: list[str]) -> list[str]:
        cleaned: list[str] = []
        for origin in origins:
            if origin == "*" or "*" in origin:
                raise ValueError("wildcard CORS origins are not allowed; list origins explicitly")
            parts = urlsplit(origin)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                raise ValueError(f"invalid CORS origin: {origin!r}")
            if parts.path not in {"", "/"} or parts.query or parts.fragment:
                raise ValueError(f"CORS origin must not contain a path or query: {origin!r}")
            cleaned.append(f"{parts.scheme}://{parts.netloc}")
        return cleaned

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        try:
            url = make_url(value)
        except Exception as exc:  # sqlalchemy raises ArgumentError
            raise ValueError("database_url is not a valid SQLAlchemy URL") from exc
        if url.get_backend_name() not in {"sqlite", "postgresql"}:
            raise ValueError("only sqlite (local) and postgresql (future) URLs are supported")
        return value

    @model_validator(mode="after")
    def _validate_ranges(self) -> Self:
        if self.min_image_side_px > self.max_image_side_px:
            raise ValueError("min_image_side_px must not exceed max_image_side_px")
        if self.environment is Environment.PRODUCTION:
            insecure = [o for o in self.cors_origins if o.startswith("http://")]
            if insecure:
                raise ValueError("production CORS origins must use https")
            if self.secret_key is None:
                raise ValueError("AUTOINSPECT_SECRET_KEY must be set in production")
            if self.cookie_secure is False:
                raise ValueError("cookies must be secure in production")
        if self.secret_key is not None and len(self.secret_key.get_secret_value()) < 32:
            raise ValueError("secret_key must be at least 32 characters")
        return self

    # ------------------------------------------------------------------ derived values
    @property
    def database_url_resolved(self) -> URL:
        """Database URL with a relative SQLite path made absolute (backend-relative)."""
        url = make_url(self.database_url)
        if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
            path = Path(url.database)
            if not path.is_absolute():
                url = url.set(database=str(resolve_backend_path(path)))
        return url

    @property
    def sqlite_path(self) -> Path | None:
        """Absolute path of the SQLite file, or ``None`` for non-file databases."""
        url = self.database_url_resolved
        if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
            return None
        return Path(url.database)

    @property
    def storage_path(self) -> Path:
        return resolve_backend_path(self.storage_dir)

    @property
    def backup_path(self) -> Path:
        return resolve_backend_path(self.backup_dir)

    @property
    def models_path(self) -> Path:
        return resolve_backend_path(self.models_dir)

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment is Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    """Process-wide settings instance (cached)."""
    return Settings()
