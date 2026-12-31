"""Developer commands (run from anywhere; paths resolve relative to ``backend/``).

    python -m app.cli db upgrade            # apply all migrations (creates the SQLite file)
    python -m app.cli db current            # show the applied revision
    python -m app.cli db history            # list migrations
    python -m app.cli db check              # fail if models and migrations have drifted
    python -m app.cli db downgrade -1 --yes # revert one migration (backs the DB up first)
    python -m app.cli storage orphans       # list stored files without a database row
    python -m app.cli storage orphans --delete  # remove them (files older than 1 hour only)
    python -m app.cli serve                 # start the API on http://localhost:8000
    python -m app.cli models list           # registered models and settings
    python -m app.cli models register RUN --version 1 --score-threshold X
    python -m app.cli models activate ID    # used for new analyses from now on
    python -m app.cli worker                # analyse queued inspections

``models register`` and ``worker`` need the inference packages (see README).

Nothing here deletes or resets an existing database. ``downgrade`` first copies the SQLite
file to the backup folder (``AUTOINSPECT_BACKUP_DIR``, default ``data/backups/``) using
SQLite's online backup API.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.config import BACKEND_DIR, Settings


def alembic_config(settings: Settings | None = None) -> Config:
    settings = settings or Settings()
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option(
        "sqlalchemy.url",
        settings.database_url_resolved.render_as_string(hide_password=False).replace("%", "%%"),
    )
    return config


def backup_sqlite(db_path: Path, backup_dir: Path | None = None) -> Path | None:
    """Copy a live SQLite database consistently (WAL-safe). Returns the backup path."""
    if not db_path.is_file():
        return None
    backup_dir = backup_dir or db_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"{db_path.stem}-{stamp}.db"
    with sqlite3.connect(db_path) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def _db(args: argparse.Namespace) -> int:
    settings = Settings()
    config = alembic_config(settings)
    if args.action == "upgrade":
        command.upgrade(config, args.revision or "head")
    elif args.action == "current":
        command.current(config, verbose=True)
    elif args.action == "history":
        command.history(config, verbose=False)
    elif args.action == "check":
        command.check(config)
    elif args.action == "downgrade":
        if not args.revision:
            print("downgrade needs a target revision, e.g. -1 or base", file=sys.stderr)
            return 2
        if not args.yes:
            print(
                "Refusing to downgrade without --yes. Downgrading drops tables or columns and "
                "their data. A backup is written to data/backups/ first.",
                file=sys.stderr,
            )
            return 2
        if settings.sqlite_path is not None:
            backup = backup_sqlite(settings.sqlite_path, settings.backup_path)
            if backup:
                print(f"Backup written to {backup}")
        command.downgrade(config, args.revision)
    return 0


def _storage(args: argparse.Namespace) -> int:
    """Report (and with --delete remove) stored files that no database row refers to."""
    from app.db.session import build_engine_from_settings, build_session_factory
    from app.services.file_cleanup import find_orphans, purge_keys
    from app.storage import LocalFileStorage

    settings = Settings()
    if settings.sqlite_path is not None and not settings.sqlite_path.is_file():
        print("Database not found. Run: python -m app.cli db upgrade", file=sys.stderr)
        return 2
    storage = LocalFileStorage(settings.storage_path)
    engine = build_engine_from_settings(settings)
    try:
        with build_session_factory(engine)() as session:
            orphans = find_orphans(
                session, storage, min_age_seconds=args.min_age or settings.orphan_min_age_seconds
            )
    finally:
        engine.dispose()
    total = sum(o.size_bytes for o in orphans)
    print(f"{len(orphans)} orphaned file(s), {total} bytes, under {storage.root}")
    for item in orphans:
        print(f"  {item.key}")
    if args.delete and orphans:
        result = purge_keys(storage, [o.key for o in orphans])
        print(f"Removed {result.removed} file(s); {len(result.failed)} could not be removed.")
        return 1 if result.failed else 0
    if orphans:
        print("Dry run. Re-run with --delete to remove them.")
    return 0


def _models(args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from app.db.session import build_engine_from_settings, build_session_factory
    from app.models import ModelVersion
    from app.models.enums import ModelTask
    from app.pipeline.segmenter import YoloSegmenter
    from app.services import model_registry as registry

    settings = Settings()
    engine = build_engine_from_settings(settings)
    try:
        with build_session_factory(engine)() as session:
            if args.action == "list":
                rows = list(session.scalars(select(ModelVersion).order_by(ModelVersion.created_at)))
            elif args.action == "register":
                rows = [
                    registry.register_run(
                        session,
                        settings.models_path,
                        args.run,
                        version=args.version,
                        score_threshold=args.score_threshold,
                        loader=YoloSegmenter,
                        split=args.split,
                    )
                ]
            elif args.action == "add-config":
                rows = [
                    registry.register_config(
                        session,
                        settings.models_path,
                        ModelTask(f"{args.kind}_config"),
                        args.config,
                        args.report,
                        version=args.version,
                    )
                ]
            elif args.action == "activate":
                rows = [registry.activate(session, settings.models_path, args.id)]
            else:
                rows = [registry.retire(session, args.id)]
            for row in rows:
                print(f"{row.id}  {row.status:<10}  {row.task}  {row.name} {row.version}")
    except registry.RegistryError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    return 0


def _worker(args: argparse.Namespace) -> int:
    import logging

    from app.db.session import build_engine_from_settings, build_session_factory
    from app.pipeline.segmenter import YoloSegmenter
    from app.storage import LocalFileStorage
    from app.worker import Worker

    settings = Settings()
    logging.basicConfig(level=settings.log_level)
    engine = build_engine_from_settings(settings)
    worker = Worker(
        build_session_factory(engine),
        LocalFileStorage(settings.storage_path),
        settings.models_path,
        YoloSegmenter,
    )
    try:
        if args.once:
            print("One run processed." if worker.run_once() else "Nothing is waiting.")
        else:
            print("Waiting for analysis requests. Stop with Ctrl+C.")
            worker.run_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        engine.dispose()
    return 0


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        access_log=False,  # the API logs every request itself, without query values
        app_dir=str(BACKEND_DIR),
        reload_dirs=[str(BACKEND_DIR / "app")] if args.reload else None,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="group", required=True)

    db = sub.add_parser("db", help="database migrations")
    db.add_argument("action", choices=["upgrade", "current", "history", "check", "downgrade"])
    db.add_argument("revision", nargs="?", default=None)
    db.add_argument("--yes", action="store_true", help="confirm a downgrade")
    db.set_defaults(func=_db)

    storage = sub.add_parser("storage", help="stored-file maintenance")
    storage.add_argument("action", choices=["orphans"])
    storage.add_argument("--delete", action="store_true", help="remove the files listed")
    storage.add_argument("--min-age", type=int, default=None, help="seconds (default 3600)")
    storage.set_defaults(func=_storage)

    models = sub.add_parser("models", help="registered models and calibrated settings")
    actions = models.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    register = actions.add_parser("register", help="register a finished training run")
    register.add_argument("run", type=Path, help="run folder written by ml/scripts/train.py")
    register.add_argument("--version", required=True)
    register.add_argument(
        "--score-threshold", type=float, required=True, help="chosen on validation data"
    )
    register.add_argument("--split", choices=["val", "test"], default="val")
    config = actions.add_parser("add-config", help="register calibrated limits")
    config.add_argument("kind", choices=["association", "severity"])
    config.add_argument("--config", type=Path, required=True, help="JSON file with the limits")
    config.add_argument("--report", type=Path, required=True, help="calibration report")
    config.add_argument("--version", required=True)
    for action in ("activate", "retire"):
        actions.add_parser(action).add_argument("id", type=uuid.UUID)
    models.set_defaults(func=_models)

    worker = sub.add_parser("worker", help="analyse queued inspections")
    worker.add_argument("--once", action="store_true", help="process one run and stop")
    worker.set_defaults(func=_worker)

    serve = sub.add_parser("serve", help="run the API with uvicorn")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=_serve)

    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
