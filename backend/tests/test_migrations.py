"""Alembic migrations: upgrade, downgrade, drift and SQLite configuration."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text

import app.models  # noqa: F401
from app.cli import backup_sqlite
from app.core.config import Settings
from app.db.base import Base
from app.db.session import build_engine
from tests.conftest import alembic_config_for, make_settings

EXPECTED_TABLES = {
    "users",
    "auth_sessions",
    "vehicles",
    "inspections",
    "inspection_images",
    "model_versions",
    "inference_runs",
    "image_analyses",
    "part_segments",
    "damage_detections",
    "damage_part_associations",
    "severity_assessments",
    "repair_cost_estimates",
    "inspection_reports",
}


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names())


def test_upgrade_downgrade_roundtrip(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    config = alembic_config_for(settings.database_url)
    engine = build_engine(settings.database_url_resolved)
    try:
        command.upgrade(config, "head")
        assert _tables(engine) == EXPECTED_TABLES | {"alembic_version"}

        command.downgrade(config, "base")
        assert _tables(engine) == {"alembic_version"}
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM alembic_version")).scalar() == 0

        command.upgrade(config, "head")
        assert _tables(engine) == EXPECTED_TABLES | {"alembic_version"}
    finally:
        engine.dispose()


def test_single_head_and_reversible_chain() -> None:
    script = ScriptDirectory.from_config(alembic_config_for("sqlite://"))
    assert len(script.get_heads()) == 1
    for revision in script.walk_revisions():
        assert revision.module.downgrade is not None


def test_models_match_migrations(engine: Engine) -> None:
    """Equivalent of ``alembic check``: no drift between ORM models and migrated schema."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []


def test_partial_unique_index_and_checks_exist(engine: Engine) -> None:
    with engine.connect() as conn:
        index_sql = conn.execute(
            text(
                "SELECT sql FROM sqlite_master "
                "WHERE type='index' AND name='uq_model_versions_one_active_per_task'"
            )
        ).scalar_one()
        table_sql = conn.execute(
            text("SELECT sql FROM sqlite_master WHERE name='severity_assessments'")
        ).scalar_one()
    assert "WHERE status = 'active'" in index_sql
    assert "ck_severity_assessments_severity_iff_assessed" in table_sql


def test_sqlite_pragmas(engine: Engine) -> None:
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert conn.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conn.execute(text("PRAGMA busy_timeout")).scalar() == 5000


def test_backup_before_downgrade(migrated_settings: Settings) -> None:
    assert migrated_settings.sqlite_path is not None
    backup = backup_sqlite(migrated_settings.sqlite_path)
    assert backup is not None and backup.is_file()
    engine = build_engine(f"sqlite:///{backup.as_posix()}")
    try:
        assert _tables(engine) >= EXPECTED_TABLES
    finally:
        engine.dispose()


def test_backup_of_missing_db_is_noop(tmp_path: Path) -> None:
    assert backup_sqlite(tmp_path / "missing.db") is None
