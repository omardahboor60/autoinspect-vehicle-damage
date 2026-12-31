# AutoInspect AI — Backend

FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 on a **local SQLite database** with **private
local image storage**. No Docker, PostgreSQL server, Redis or cloud service is required.

> **Scope.** Accounts and cookie sessions (Argon2id, rotating refresh tokens, CSRF),
> owner-scoped vehicles and inspections, private photo upload/download, health and status
> endpoints. A separate worker analyses photos once trained models are registered.
> The models are not in the repository; until they are registered,
> `POST /inspections/{id}/analysis` returns `503 ANALYSIS_UNAVAILABLE`. The API never returns simulated predictions, severity
> categories or repair costs.

## Requirements

- Python **3.11+** (developed and tested with 3.14 on Windows 11)
- No other services

## Setup (Windows PowerShell, from `backend/`)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -c requirements.lock -e ".[dev]"
```

> **Windows Smart App Control / Application Control.** If `mypy` fails with *"DLL load
> failed … An Application Control policy has blocked this file"*, install it as pure Python:
> `.\.venv\Scripts\python -m pip install --force-reinstall --no-binary mypy "mypy==1.17.1"`
> then `.\.venv\Scripts\python -m pip uninstall -y librt`.

Optional: copy `.env.example` to `.env` and adjust values. Every setting is documented there.

## Runtime data

| Item | Default location | Setting |
| --- | --- | --- |
| Database file | `backend/data/autoinspect.db` (+ `-wal`/`-shm` while open) | `AUTOINSPECT_DATABASE_URL` |
| Uploaded photos and thumbnails | `backend/data/uploads/` | `AUTOINSPECT_STORAGE_DIR` |
| SQLite backups | `backend/data/backups/` | `AUTOINSPECT_BACKUP_DIR` |
| Registered models and reports | `backend/data/models/` | `AUTOINSPECT_MODELS_DIR` |
| Development signing key | `backend/data/.secret_key` | `AUTOINSPECT_SECRET_KEY_FILE` / `AUTOINSPECT_SECRET_KEY` |

All of `backend/data/` is git-ignored. If the project is in a synced folder (OneDrive, Dropbox), set
absolute paths outside it before using real photos (example in
[`../README.md`](../README.md#privacy-and-synced-folders)).
Changing a path does not move existing data; the application never moves, overwrites or deletes
existing runtime data on its own.

## Database (SQLite + Alembic)

The schema is created **only** by Alembic. The API never calls `create_all()` and never
creates the database file implicitly: until you migrate, `/api/v1/health/ready` reports
`not_ready` with the hint *"Run: alembic upgrade head"*. Step 3 reuses the 14 tables of revision
`0001`; it needed no new migration.

```powershell
.\.venv\Scripts\python -m app.cli db upgrade            # create / upgrade to the latest schema
.\.venv\Scripts\python -m app.cli db current            # show the applied revision
.\.venv\Scripts\python -m app.cli db history            # list migrations
.\.venv\Scripts\python -m app.cli db check              # fail if models and migrations drifted
.\.venv\Scripts\python -m app.cli db downgrade -1 --yes # revert one step (backs up the DB first)
```

The plain Alembic commands work too (`.\.venv\Scripts\alembic upgrade head`, …).
`app.cli db downgrade` refuses to run without `--yes` and always writes a consistent SQLite
backup to the backup directory first. Nothing resets or deletes an existing database.

SQLite connection settings (applied to every connection): `foreign_keys=ON`,
`journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`.

## Start the API

```powershell
.\.venv\Scripts\python -m app.cli serve --reload
# or: .\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

- API: <http://localhost:8000/api/v1>
- Interactive docs: <http://localhost:8000/docs> (ReDoc: `/redoc`, schema: `/api/v1/openapi.json`)

| Area | Endpoints |
| --- | --- |
| Health | `GET /health`, `GET /health/ready`, `GET /system/status` |
| Auth | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `/auth/change-password`; `GET`/`PATCH`/`DELETE /auth/me` |
| Vehicles | `POST`/`GET /vehicles`, `GET`/`PATCH`/`DELETE /vehicles/{id}` |
| Inspections | `POST`/`GET /inspections`, `GET /inspections/stats`, `GET`/`PATCH`/`DELETE /inspections/{id}` |
| Photos | `POST`/`GET /inspections/{id}/images`, `GET`/`DELETE /inspections/{id}/images/{image_id}`, `GET …/content[?variant=thumbnail]` |
| Analysis | `POST /inspections/{id}/analysis` (`503 ANALYSIS_UNAVAILABLE` without active models), `GET /inspections/{id}/results` |
| Reports | `POST`/`GET /inspections/{id}/reports`, `GET /inspections/{id}/reports/{report_id}/pdf` |

All paths are under `/api/v1`. Full contract: [`../docs/API_CONTRACTS.md`](../docs/API_CONTRACTS.md).

## Authentication and security (summary)

Details: [`../docs/SYSTEM_ARCHITECTURE.md`](../docs/SYSTEM_ARCHITECTURE.md) §16.

- **Passwords:** Argon2id (argon2-cffi defaults), rehashed on login when parameters change.
  Policy: 10–128 characters, at least one letter and one digit or symbol, not one repeated
  character, not a common password, must not contain the email address or its local part.
- **Sessions:** one `auth_sessions` row per sign-in. Cookies are `HttpOnly`, `SameSite`, and
  `Secure` in production:
  - `autoinspect_access` (path `/api`, 15 min): signed token naming the session; every request
    still checks the session row, so logout and revocation take effect immediately.
  - `autoinspect_refresh` (path `/api/v1/auth`, until the 7-day absolute expiry): random token,
    stored only as a SHA-256 hash, **rotated** on every refresh. Re-using a rotated token after
    a 30-second grace period revokes all of the user's sessions.
- **CSRF:** state-changing requests are refused when `Origin` is not an allowed origin or
  `Sec-Fetch-Site` is `cross-site`; authenticated ones also require the session-bound
  `X-CSRF-Token` header (returned in the session response body, kept in memory by the
  frontend). Sign-in endpoints require `X-Requested-With`, which forces a CORS preflight.
- **Throttling:** 5 failed logins per email and 20 per IP per 15 minutes; 10 registrations per
  IP per hour (`429 TOO_MANY_ATTEMPTS` with `Retry-After`). In-memory, per process.
- **Authorization:** every vehicle, inspection and photo query is scoped to the signed-in owner
  in the service/repository layer. Resources of other users return `404`, so their existence
  is not revealed. There is no admin bypass and no way to register as admin.
- **Signing key:** `AUTOINSPECT_SECRET_KEY` (≥ 32 characters) is required in production. In
  development, a random key is generated once into `AUTOINSPECT_SECRET_KEY_FILE`.

## Photos: upload, storage, delivery

`app/services/image_processing.py` (pure) and `app/services/image_ingest.py` (storage + DB):

1. Inspection must be owned, a draft, and below the photo limit (20, configurable).
2. Request bodies over the size limit are refused early (`413`); the upload is read in chunks.
3. Format detected by **decoding** with Pillow (JPEG, PNG, WebP only; animations rejected). The
   filename and client content type are ignored.
4. Pixel count checked from the header **before** decoding (decompression bombs).
5. Full decode: truncated/corrupted files rejected.
6. EXIF orientation applied, then pixels copied into a fresh image: EXIF (incl. GPS), XMP, ICC
   and text chunks are dropped.
7. Dimension limits; canonical re-encode; SHA-256; JPEG thumbnail.
8. Stored under opaque keys `inspections/<uuid>/images/<uuid>.<ext>`; the user's filename is
   kept only as sanitised display text. Duplicate photos in one inspection are rejected (`409`).

Photos are delivered only by `GET …/images/{image_id}/content` after the ownership check, with
`Cache-Control: private, max-age=300`, `ETag`, `Vary: Cookie` and `X-Content-Type-Options:
nosniff`. There is no static route and no filesystem path in any response.

**Deletion and cleanup.** Database rows are deleted and committed first; files are removed
afterwards. If a file cannot be removed (e.g. locked by antivirus or OneDrive), the response
reports `pending_cleanup_files > 0` and the database stays consistent. Leftover files are found
and removed with the maintenance command, which only ever touches valid application storage
keys that no database row references and that are older than one hour:

```powershell
.\.venv\Scripts\python -m app.cli storage orphans            # list only
.\.venv\Scripts\python -m app.cli storage orphans --delete   # remove them
```

## Tests and quality checks

```powershell
.\.venv\Scripts\python -m pytest            # skips: symlinks on Windows, test_segmenter.py without the inference packages
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
.\.venv\Scripts\python -m mypy              # strict
.\.venv\Scripts\python -m app.cli db check  # models vs. migrations
```

Tests create their own SQLite files, storage folders and signing keys under pytest's temporary
directory and generate images in memory; they never touch `backend/data/` or real photos.

| File | Covers |
| --- | --- |
| `test_auth.py` | registration, password policy, login, logout, refresh rotation and reuse, expiry, CSRF, origin checks, rate limits, profile, password change, no admin bypass |
| `test_resources.py` | vehicle and inspection CRUD, idempotent creation, listing (pagination, search, filter, sort, stats), cross-user isolation, analysis `503`, persistence across restart, account deletion |
| `test_pipeline.py` | mask encoding, damage-to-part matching, damage ratio, severity limits |
| `test_worker.py` | model registry, queue, worker, stored results, failures (with stand-in models) |
| `test_segmenter.py` | the real Ultralytics adapter with untrained weights |
| `test_image_api.py` | valid uploads, invalid formats, oversized, duplicate, limit, draft lock, protected download and caching, EXIF/GPS removal, deletion, storage failure and orphan recovery |
| other files | config, migrations, DB integrity, image processing/ingest, storage, AI contracts, health |

## Layout

```
app/
  main.py            app factory: middleware, CORS, error handlers, routers
  cli.py             db, storage orphans, models, worker, serve
  worker.py          analysis worker (separate process)
  pipeline/          model adapter, masks, association, severity
  api/deps.py        dependency injection (settings, sessions, storage, auth, services)
  api/v1/            health, system, auth, vehicles, inspections, images, inference, results
  core/              config, errors (RFC 9457), security middleware, passwords, tokens, rate limit
  db/                declarative base, portable types, engine/session
  models/            14 SQLAlchemy models + status enums
  repositories/      owner-scoped data access
  schemas/           API schemas and AI pipeline contracts
  services/          auth, inspections, image processing/ingest, file cleanup, system status
  storage/           StorageBackend protocol + local filesystem backend
migrations/          Alembic environment and versions
tests/               pytest suite
data/                SQLite DB, uploads, backups, dev signing key (git-ignored)
```

## AI integration boundary

`app/schemas/ai.py` defines the typed contracts (masks, instances, association, damage ratio
`|D ∩ P| / |P|`, severity status, cost status, model versions, run status, report snapshot).
Validation enforces the project rules: no severity category without a calibrated severity
configuration, no cost amount without a trained cost model, no predictions on unprocessed
images. The API process never imports PyTorch and does not need NumPy; the worker is a separate process.

### Reports

`app/services/report_service.py` stores a fixed copy of a finished analysis; `report_pdf.py` draws the
PDF from it when it is downloaded. No text is generated by a language model. Libraries: `fpdf2`
(LGPL-3.0) and `uharfbuzz` (Apache-2.0). Fonts: DejaVu Sans in `app/assets/fonts`, with its licence.

### Analysis worker

The worker needs the inference packages (PyTorch and Ultralytics, a large download). Use a
separate environment, so that the API environment stays small:

```powershell
py -3 -m venv .venv-worker
.\.venv-worker\Scripts\python -m pip install -e ".[inference]"
```

Register and activate a finished training run (one for `car_parts`, one for `vehide`), then start
the worker next to the API:

```powershell
.\.venv-worker\Scripts\python -m app.cli models register <run folder> --version 1 --score-threshold <value>
.\.venv-worker\Scripts\python -m app.cli models activate <id>
.\.venv-worker\Scripts\python -m app.cli worker
```

- `register` refuses setup tests, and metrics that belong to other weights. Metrics are copied from
  the generated file; there is no way to type them in. The score threshold has no default: it must be
  chosen on validation data.
- Model files are stored under their SHA-256 and checked before every load. A changed or missing
  file fails the run; no other model is used instead. Only register `.pt` files from your own
  training, because opening such a file can run code.
- `models add-config association|severity --config FILE --report FILE --version V` registers
  calibrated limits. Without them a damage is not linked to a part, or has no severity category.
- A run whose worker stops answering for 15 minutes is repeated, at most three times in total.
  Ctrl+C returns the current run to the queue; photos that are finished are kept.

## Future PostgreSQL migration

See [`../docs/DATABASE_DESIGN.md`](../docs/DATABASE_DESIGN.md) §6. In short: install a driver
(e.g. `psycopg[binary]`), set `AUTOINSPECT_DATABASE_URL=postgresql+psycopg://…`, run
`alembic upgrade head` against an empty database, then copy data table by table. The in-memory
rate limiter would then need a shared store if several API processes run.
