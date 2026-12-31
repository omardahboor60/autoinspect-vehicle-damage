"""Alembic environment.

URL resolution order:
1. ``config.attributes["connection"]`` - an open connection supplied by tests/tools;
2. ``config.get_main_option("sqlalchemy.url")`` - set programmatically (e.g. tests);
3. ``Settings().database_url_resolved`` - ``AUTOINSPECT_DATABASE_URL`` / backend default.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.core.config import Settings
from app.db.base import Base
from app.db.session import build_engine

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    explicit = config.get_main_option("sqlalchemy.url")
    if explicit:
        return explicit
    return Settings().database_url_resolved.render_as_string(hide_password=False)


def _configure(connection: Connection) -> None:
    is_sqlite = connection.dialect.name == "sqlite"
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        # SQLite cannot ALTER most constraints; batch mode rebuilds tables instead.
        render_as_batch=is_sqlite,
        # app.db.session hands BEGIN/COMMIT to SQLAlchemy, so SQLite DDL is transactional:
        # a failing migration rolls back completely instead of leaving a half-applied schema.
        transactional_ddl=True,
    )


def _set_sqlite_foreign_keys(connection: Connection, enabled: bool) -> None:
    # Must run outside a transaction (PRAGMA foreign_keys is a no-op inside one), so it is
    # issued on the raw autocommit DBAPI connection.
    raw = connection.connection.driver_connection
    if raw is not None:
        raw.execute(f"PRAGMA foreign_keys = {'ON' if enabled else 'OFF'}")


def _assert_sqlite_foreign_keys_intact(connection: Connection) -> None:
    raw = connection.connection.driver_connection
    if raw is None:
        return
    violations = raw.execute("PRAGMA foreign_key_check").fetchall()
    if violations:
        raise RuntimeError(f"foreign key violations after migration: {violations[:5]!r}")


def _run_with_connection(connection: Connection) -> None:
    is_sqlite = connection.dialect.name == "sqlite"
    if is_sqlite:
        # Batch migrations rebuild tables with DROP TABLE, which with foreign keys enabled
        # would fire ON DELETE CASCADE on child rows. Disable enforcement during the
        # migration, then verify integrity explicitly before handing the connection back.
        _set_sqlite_foreign_keys(connection, enabled=False)
    try:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()
        if is_sqlite:
            if connection.in_transaction():
                connection.commit()
            _assert_sqlite_foreign_keys_intact(connection)
    finally:
        if is_sqlite:
            _set_sqlite_foreign_keys(connection, enabled=True)


def run_migrations_offline() -> None:
    url = _url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=url.startswith("sqlite"),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    supplied = config.attributes.get("connection")
    if isinstance(supplied, Connection):
        _run_with_connection(supplied)
        return

    engine = build_engine(_url(), create_parent_dir=True)
    try:
        with engine.connect() as connection:
            _run_with_connection(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
