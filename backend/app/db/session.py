"""Engine and session management.

SQLite configuration (applied on every new DBAPI connection):

* ``PRAGMA foreign_keys = ON``  - SQLite does not enforce foreign keys by default.
* ``PRAGMA journal_mode = WAL`` - concurrent readers while one writer commits (file DBs).
* ``PRAGMA busy_timeout``       - wait instead of failing immediately on a locked DB.
* ``PRAGMA synchronous = NORMAL`` - the recommended durability level with WAL.

The pysqlite driver's implicit transaction handling is disabled and SQLAlchemy emits
``BEGIN`` itself, so PRAGMAs run outside transactions and SAVEPOINTs behave correctly
(see the SQLAlchemy "Serializable isolation / Savepoints / Transactional DDL" recipe).

A transaction that reads first and writes later fails at once with "database is locked", without
the busy timeout, when another process (the analysis worker) writes in between. Requests that
change data therefore use ``writing_engine``: they take the write lock first, and wait for it.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

SQLITE_BUSY_TIMEOUT_MS = 5000
WRITING = "autoinspect_writing"


def _configure_sqlite(engine: Engine, *, use_wal: bool) -> None:
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: Any, _record: Any) -> None:
        # Hand transaction control to SQLAlchemy (see module docstring).
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
            if use_wal:
                cursor.execute("PRAGMA journal_mode = WAL")
                cursor.execute("PRAGMA synchronous = NORMAL")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(conn: Any) -> None:
        writing = conn.get_execution_options().get(WRITING, False)
        conn.exec_driver_sql("BEGIN IMMEDIATE" if writing else "BEGIN")


def build_engine(url: URL | str, *, echo: bool = False, create_parent_dir: bool = False) -> Engine:
    """Create an engine for ``url``.

    ``create_parent_dir`` creates the directory of a SQLite file (used by migrations only,
    so the API process never creates a database implicitly).
    """
    engine_url = make_url(url)
    is_sqlite = engine_url.get_backend_name() == "sqlite"
    is_file_db = bool(is_sqlite and engine_url.database and engine_url.database != ":memory:")

    if is_file_db and create_parent_dir and engine_url.database:
        Path(engine_url.database).parent.mkdir(parents=True, exist_ok=True)

    # Values of a failed statement (email, password hash) must not reach the log.
    kwargs: dict[str, Any] = {"echo": echo, "future": True, "hide_parameters": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_pre_ping"] = True

    engine = create_engine(engine_url, **kwargs)
    if is_sqlite:
        _configure_sqlite(engine, use_wal=is_file_db)
    return engine


def build_engine_from_settings(settings: Settings) -> Engine:
    return build_engine(settings.database_url_resolved)


def writing_engine(engine: Engine) -> Engine:
    """The same connections, but every transaction reserves the write lock at its start (SQLite)."""
    return engine.execution_options(**{WRITING: True})


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def transaction(session: Session) -> Iterator[Session]:
    """Run a unit of work: commit on success, roll back on any exception."""
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
