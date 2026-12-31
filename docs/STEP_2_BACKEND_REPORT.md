# AutoInspect AI — Step 2 Backend Implementation Report

> **Scope:** Step 2, "Local Backend, Database & API Foundation".
> **Date:** 2026-12-21.
> **Basis:** this report states only results that were executed and observed during Step 2.
> Items that are not implemented are labelled **Not implemented**.

## Summary

| Area | Status |
| --- | --- |
| FastAPI backend (port 8000) | **Implemented** |
| SQLite database, 14 tables via Alembic | **Implemented.** Revision `0001` applied to `backend/data/autoinspect.db` |
| Image validation, sanitisation and storage service | **Implemented and tested** (internal service, no HTTP route) |
| Health, readiness and system-status endpoints | **Implemented and tested** |
| AI pipeline contracts (typed schemas) | **Implemented and tested.** No inference |
| Frontend API client and live backend status | **Implemented.** Verified in the browser |
| Authentication, inspection CRUD, upload endpoints | **Not implemented** (Step 3) |
| Model inference, training, calibration, cost estimation | **Not implemented.** No models exist |

---

## 1. Files Created and Modified

### 1.1 Backend (all created)

| Path | Purpose |
| --- | --- |
| `backend/pyproject.toml` | Dependencies, plus ruff, mypy (strict) and pytest configuration |
| `backend/alembic.ini` | Alembic configuration (no database URL stored in the file) |
| `backend/.env.example` | All `AUTOINSPECT_*` settings with their defaults |
| `backend/README.md` | Setup, migrations, startup, tests, privacy notes |
| `backend/data/README.md` | Explains the git-ignored runtime data folder |
| `backend/app/__init__.py` | Package and version (`0.2.0`) |
| `backend/app/main.py` | App factory: CORS, middleware, error handlers, routers |
| `backend/app/cli.py` | `db upgrade/current/history/check/downgrade` and `serve` |
| `backend/app/core/config.py` | Settings (pydantic-settings, prefix `AUTOINSPECT_`, validated) |
| `backend/app/core/errors.py` | Error classes and RFC 9457 problem responses |
| `backend/app/core/security.py` | Request IDs, filename sanitising, security headers |
| `backend/app/db/base.py` | Declarative base, naming convention, mixins, enum helper |
| `backend/app/db/types.py` | Portable types: `UTCDateTime`, `MoneyDecimal`, `JSONDocument` |
| `backend/app/db/session.py` | Engine factory, SQLite PRAGMAs, session factory, transaction helper |
| `backend/app/models/enums.py` | All status enums |
| `backend/app/models/identity.py` | `users`, `auth_sessions` |
| `backend/app/models/inspection.py` | `vehicles`, `inspections`, `inspection_images` |
| `backend/app/models/registry.py` | `model_versions` |
| `backend/app/models/inference.py` | `inference_runs`, `image_analyses`, `part_segments`, `damage_detections`, `damage_part_associations`, `severity_assessments`, `repair_cost_estimates` |
| `backend/app/models/report.py` | `inspection_reports` |
| `backend/app/repositories/inspection_images.py` | Inspection and inspection-image data access |
| `backend/app/repositories/system.py` | DB ping, migration revision, active model versions |
| `backend/app/schemas/common.py` | Base schema, `ProblemDetail`, shared error responses |
| `backend/app/schemas/system.py` | Health, readiness and system-status responses |
| `backend/app/schemas/ai.py` | AI pipeline contracts (masks, instances, association, severity, cost, report snapshot) |
| `backend/app/schemas/resources.py` | Request and response schemas prepared for Step 3 (not routed) |
| `backend/app/services/image_processing.py` | Pure image validation, sanitisation and re-encoding |
| `backend/app/services/image_ingest.py` | Storage plus DB ingest with compensation on failure |
| `backend/app/services/system_status.py` | Health, readiness, feature and pipeline status |
| `backend/app/storage/base.py` | `StorageBackend` protocol, key validation, key builder |
| `backend/app/storage/local.py` | `LocalFileStorage` implementation |
| `backend/app/api/deps.py` | Dependency injection |
| `backend/app/api/v1/health.py`, `system.py` | Implemented endpoints |
| `backend/app/api/v1/auth.py`, `vehicles.py`, `inspections.py`, `images.py`, `inference.py`, `results.py`, `reports.py` | Empty routers prepared for later steps (no routes) |
| `backend/migrations/env.py`, `script.py.mako` | Alembic environment |
| `backend/migrations/versions/20261221_0001_initial_schema.py` | Initial schema (14 tables) |
| `backend/tests/` (10 files) | `conftest.py`, `__init__.py` and 8 test modules |
| `backend/data/autoinspect.db` | Local database (git-ignored), created by `db upgrade` |
| `backend/data/uploads/` | Image storage folder (git-ignored, currently empty) |

### 1.2 Frontend

| Path | Change |
| --- | --- |
| `frontend/src/lib/api/config.ts` | **Created.** API base URL from `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`) |
| `frontend/src/lib/api/schemas.ts` | **Created.** Zod schemas mirroring backend responses |
| `frontend/src/lib/api/client.ts` | **Created.** Typed `apiRequest`, `ApiError`, timeout, network and invalid-response handling |
| `frontend/src/lib/api/use-backend-status.ts` | **Created.** Shared, deduplicated backend-status hook |
| `frontend/src/components/feedback/backend-status.tsx` | **Created.** Header status pill and dashboard "Backend connection" card |
| `frontend/src/components/layout/app-shell.tsx` | **Modified.** Static "not connected" pill replaced by the live pill; preview-card wording made accurate |
| `frontend/src/app/(app)/dashboard/page.tsx` | **Modified.** Notice wording updated; backend card added. Layout and design unchanged |
| `frontend/.env.example` | **Modified.** Added `NEXT_PUBLIC_API_BASE_URL` |

### 1.3 Repository and documentation

| Path | Change |
| --- | --- |
| `docs/API_CONTRACTS.md` | **Created** |
| `docs/STEP_2_BACKEND_REPORT.md` | **Created** (this file) |
| `docs/SYSTEM_ARCHITECTURE.md` | **Modified.** Status line, §14 table and new §15 "Step 2 Local-Development Adaptation". The original design text is kept |
| `docs/DATABASE_DESIGN.md` | **Modified.** Status line and new §6 "SQLite Local-Development Adaptation". §1–§5 are kept |
| `README.md` (root) | **Rewritten** for the current project state |
| `.gitignore` (root) | **Created.** Env files, venvs, caches, DB files, uploads, ML data, model weights, Node output |
| `ml/README.md`, `ml/data/README.md`, `ml/{configs,scripts,notebooks,reports}/.gitkeep` | **Created.** Structure only, no data |

Not modified: `docs/AutoInspect_AI_Research.docx`, the other planning documents, and the research datasets.

---

## 2. Backend Architecture

```
Next.js (localhost:3000)
   │  fetch, JSON, credentials: include   (CORS allow-list: localhost:3000, 127.0.0.1:3000)
   ▼
FastAPI (localhost:8000/api/v1)
   api/v1 routers ──► services ──► repositories ──► SQLAlchemy 2 ──► SQLite (WAL, FKs on)
                         │
                         └──► StorageBackend protocol ──► LocalFileStorage (backend/data/uploads)
```

| Layer | Responsibility |
| --- | --- |
| `api/` | HTTP only: routing, dependency injection, response models |
| `services/` | Business logic (image processing, ingest, system status) |
| `repositories/` | Database access |
| `models/` | SQLAlchemy ORM models, 14 tables |
| `schemas/` | Pydantic v2 contracts for the API, the AI pipeline and future resources |
| `storage/` | File storage behind a protocol, so an S3-compatible backend can replace local disk |
| `core/` | Settings, errors, security helpers |

### Cross-cutting behaviour (all covered by tests)

**Settings**
- Read from environment variables or `backend/.env`.
- Startup fails on invalid configuration: a wildcard or invalid CORS origin, an unsupported database scheme, inconsistent image limits, or non-HTTPS origins in production.

**Errors**
- Every error is RFC 9457 `application/problem+json` with `code`, `detail`, `instance` and `request_id`.
- Validation errors never echo submitted values.
- 500 responses are generic.

**Request handling**
- Each request gets an `X-Request-ID`, either the validated client value or a generated one.
- Security headers on every response: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CORP, Permissions-Policy.
- `Cache-Control: no-store` on `/api/*`.

**Startup**
- The app never calls `create_all()` and never creates the database file.
- PyTorch is not imported and no model weights are loaded.

---

## 3. SQLite Database and Alembic Migration Status

**Status of `backend/data/autoinspect.db`**

| Check | Result |
| --- | --- |
| `python -m app.cli db current` | `Rev: 0001 (head)` |
| `python -m app.cli db check` | `No new upgrade operations detected.` |
| Tables (read-only inspection) | `users`, `auth_sessions`, `vehicles`, `inspections`, `inspection_images`, `model_versions`, `inference_runs`, `image_analyses`, `part_segments`, `damage_detections`, `damage_part_associations`, `severity_assessments`, `repair_cost_estimates`, `inspection_reports`, plus `alembic_version` |
| `alembic_version` | `0001` |
| Seed data | **None.** No users, no default credentials, no model versions, no AI results |

**Schema features**
- UUID primary keys.
- UTC timestamps; naive datetimes are rejected.
- Named foreign keys, with CASCADE, RESTRICT or SET NULL as documented.
- Unique constraints, including `(inspection_id, sha256)`.
- Named CHECK constraints for every status and invariant.
- A partial unique index for one active model version per task.

**SQLite connection settings**
- `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`.
- SQLAlchemy issues `BEGIN` itself, so migrations are transactional.

**Migration safety**
- Batch mode is used on SQLite.
- Foreign-key enforcement is suspended during a migration, and `PRAGMA foreign_key_check` must pass afterwards.
- `db downgrade` refuses to run without `--yes` (observed: exit code 2) and backs up the database to `data/backups/` first.

**Migration cycle verified on a scratch database:** upgrade head → check → downgrade base → upgrade head.

**Local-development adaptation:** SQLite replaces the PostgreSQL target only for local development. `DATABASE_DESIGN.md` §6 documents:
- how each PostgreSQL feature is mapped (citext, jsonb, enums, numeric, partial index);
- that `SKIP LOCKED` is not available on SQLite;
- the migration path back to PostgreSQL.

---

## 4. Image Storage Implementation

**Processing pipeline (`image_processing.py`)**
1. Rejects empty files and files over `max_upload_bytes` (default 15 MiB).
2. Detects the format by decoding with Pillow. Only JPEG, PNG and WebP are accepted, and animated images are rejected. The filename and the declared content type are ignored.
3. Checks the pixel count from the header **before** decoding, to stop decompression bombs. Pillow's bomb warning is turned into an error.
4. Runs `verify()` and then a full `load()`, so truncated or corrupted files are rejected.
5. Applies the EXIF orientation, then copies the pixels into a new RGB image. This drops EXIF (including GPS), XMP, ICC and text chunks.
6. Checks dimension limits (256–12000 px per side by default).
7. Re-encodes the image, computes SHA-256 over the canonical bytes, and creates a JPEG thumbnail (max 480 px).

**Ingest (`image_ingest.py`)**
- Checks that the inspection exists.
- Rejects duplicates by SHA-256 within one inspection; this is also enforced by a database UNIQUE constraint.
- Writes the files first, then inserts the row inside a savepoint. If any step fails, the written files are deleted.
- Deletion removes the row first and purges the files only after commit.

**Storage (`storage/local.py`)**
- Keys are opaque and generated by the server: `inspections/<uuid>/images/<uuid>.<ext>` and `…/thumbnails/<uuid>.jpg`.
- Keys are validated by regex, and resolved paths must stay inside the storage root (path-traversal protection).
- Writes are atomic: a temporary file is written, then replaced into place.
- Deletes are idempotent and remove empty directories.
- A health check confirms the folder is writable.

**Exposure**
- No upload or download HTTP route exists in Step 2.
- The storage folder is never mounted as a static route.
- Only the sanitised original filename is kept, and only as display metadata.

---

## 5. API Endpoints Implemented

| Method & path | Behaviour (verified) |
| --- | --- |
| `GET /api/v1/health` | 200 `{status:"ok", service, version, time}`. No database access |
| `GET /api/v1/health/ready` | 200 `ready` when the database, migrations and storage pass; 503 `not_ready` otherwise. When the database file is missing it reports "Run: alembic upgrade head" and does not create the file |
| `GET /api/v1/system/status` | Feature states and per-stage pipeline status (below). Contains no paths or secrets |
| `GET /docs`, `GET /redoc`, `GET /api/v1/openapi.json` | API documentation (can be turned off with `AUTOINSPECT_DOCS_ENABLED=false`) |

**`/system/status` output (live server, Step 2)**

Features:

| Feature | State |
| --- | --- |
| authentication | `not_implemented` |
| inspection_management | `not_implemented` |
| image_upload | `not_implemented` |
| image_processing | `internal_only` |
| automated_analysis | `unavailable` |
| reports | `not_implemented` |

Pipeline:

| Stage | Status |
| --- | --- |
| part_segmentation | `model_unavailable` |
| damage_segmentation | `model_unavailable` |
| association | `not_calibrated` |
| severity | `not_calibrated` |
| repair_cost | `model_unavailable` |
| report | `not_implemented` |

A stage becomes `available` only when an active `model_versions` row exists for its task. There are none.

**Not exposed:** any inspection, vehicle, image, result or report route. `GET /api/v1/inspections` returns 404. The routers are empty placeholders documented for Step 3.

The full contract is in `docs/API_CONTRACTS.md`.

---

## 6. Backend and Frontend Test Results

All results below were produced by commands run on this machine (Windows 11, Python 3.14.4, Node).

### 6.1 Backend

| Command | Result |
| --- | --- |
| `python -m pytest` | **128 passed, 1 skipped, 1 warning** |
| `ruff check .` | `All checks passed!` |
| `ruff format --check .` | `58 files already formatted` |
| `python -m mypy` (strict) | `Success: no issues found in 57 source files` |
| `python -m app.cli db check` | `No new upgrade operations detected.` |

Tests per module:

| Module | Tests | Covers |
| --- | --- | --- |
| `test_api.py` | 14 | Endpoints, readiness without a database (and the file is not created), CORS allow/deny, security headers, request ID, problem+json, no input echo, no private routes |
| `test_config.py` | 12 | Defaults, env overrides, rejection of invalid origins, URLs and limits |
| `test_contracts.py` | 22 | AI contract rules (severity, cost, association, masks, report disclaimers, no totals) |
| `test_db_integrity.py` | 15 | FK enforcement, cascades, RESTRICT, CHECK and UNIQUE constraints, partial index, UTC handling |
| `test_image_ingest.py` | 12 | Ingest, duplicates, compensation on failure, deletion |
| `test_image_processing.py` | 27 | Formats, spoofed extensions, bombs, truncation, EXIF/GPS stripping, orientation, limits, thumbnails |
| `test_migrations.py` | 7 | Upgrade, downgrade and re-upgrade round trip; single head; models match migrations; partial index and CHECKs present; SQLite PRAGMAs; backup before downgrade |
| `test_storage.py` | 20 (1 skipped) | Key validation, traversal, atomic writes, deletes, health check |

- **Skipped test:** `test_storage.py:84` (symlink escape). The OS reported "symlinks not permitted on this system". The path-containment check it targets is covered by the other traversal tests.
- **Warning:** a `StarletteDeprecationWarning` raised inside `starlette.testclient` about httpx. It comes from the library, not project code.
- All tests use pytest temporary directories and in-memory generated images. No real photos or `backend/data/` files are touched.

### 6.2 Frontend

| Command | Result |
| --- | --- |
| `npm run check` (typecheck + ESLint + Prettier) | Types generated, `tsc --noEmit` clean, ESLint clean, `All matched files use Prettier code style!` |
| `npm run build` | `Compiled successfully`, 14/14 static pages generated |
| Route smoke test against the production build | 200 for `/`, `/research`, `/dashboard`, `/inspections`, `/inspections/new`, `/inspections/x1`, `/inspections/x1/report`, `/login`, `/register`, `/settings`; **404** for `/dev/viewer-preview` (production gate works) |

### 6.3 End-to-end check in the browser

- **Backend running:** the header pill read "Backend connected · sign-in not available yet". The dashboard card showed API `v0.2.0 · development`, Database `sqlite · schema current`, Image storage `Writable`, and feature badges for "Not available yet" / "Unavailable".
- **Backend stopped:** "Recheck" switched both to "Preview mode · backend not reachable". The card shows the startup hint, and the app keeps working.
- **Live server responses:**
  - 200 for `/api/v1/health`, `/api/v1/health/ready`, `/docs` and `/api/v1/openapi.json`.
  - 404 for `/api/v1/inspections`.

---

## 7. Issues Encountered and Resolutions

| # | Issue | Resolution |
| --- | --- | --- |
| 1 | Alembic failed: "Can't locate timezone: UTC" (no `tzdata`) | Removed the `timezone` option from `alembic.ini`. Timestamps are UTC in application code |
| 2 | `alembic.ini` written with a UTF-8 BOM, causing `MissingSectionHeaderError` | Rewrote it as UTF-8 without BOM |
| 3 | Autogenerated migration referenced an undefined `Text()` | Changed to `sa.Text()`; set "Revises: (none)"; formatted with ruff |
| 4 | SQLite batch table rebuilds could trigger `ON DELETE CASCADE` | Migrations suspend FK enforcement and run `PRAGMA foreign_key_check` before finishing |
| 5 | pysqlite does not make DDL transactional by default | `isolation_level=None` plus an explicit `BEGIN` on SQLAlchemy's begin event |
| 6 | The active-model CHECK constraint was tautological | Rewritten as `status <> 'active' OR (activated_at IS NOT NULL AND retired_at IS NULL)` |
| 7 | A PowerShell 5.1 `-replace` with a scriptblock corrupted `models/inference.py` | The file was rewritten in full and re-verified by the tests |
| 8 | mypy's compiled DLLs (and `librt`) blocked by Windows Application Control | Installed `mypy==1.17.1` from source (`--no-binary mypy`) and removed `librt`. Documented in `backend/README.md` |
| 9 | mypy strict errors in tests (`**dict[str, object]`; dict literals passed as models) | Typed as `dict[str, Any]`; added a `_part()` helper |
| 10 | The validation-echo test first passed the value through the URL, which `instance` reflects | Changed the test to a JSON body; moved the test model to module level so FastAPI treats it as a body |
| 11 | `EmailStr` needs the extra `email-validator` package | Replaced with a pattern-constrained string type (and a lower-case CHECK in the DB) |
| 12 | Ruff findings (E501, RUF001, PTH105, RUF100, SIM300) | Fixed in code; no rules disabled for them |
| 13 | Frontend status hook could show stale state in a newly mounted component | Reimplemented with `useSyncExternalStore` over a shared store; rebuilt and re-verified |
| 14 | Port 3000 was occupied by the user's own `next dev`, which returned 500 because Turbopack ran out of disk space ("os error 112") | Verified on port 3001 with a temporary CORS override for that check only. The user's process was left running. **Action for the user:** free disk space (≈1.1 GB free at the end of Step 2) and restart `npm run dev` |

---

## 8. Remaining Limitations

**Not implemented (by design, for Step 3 and later)**
- Authentication, sessions, CSRF protection and authorization.
- Vehicle and inspection CRUD; HTTP image upload and download.
- Job queue or inference worker. `SKIP LOCKED` is unavailable on SQLite, so a single-worker claim strategy is planned (`DATABASE_DESIGN.md` §6.1).
- Model inference, training, dataset processing, severity calibration and repair-cost estimation. No trained models, thresholds or price data exist.
- Report generation.

**Known caveats**
- **Privacy:** the repository is in a OneDrive-synced folder, so `backend/data/` (database and uploads) may sync to the cloud. Set `AUTOINSPECT_STORAGE_DIR`, and optionally the database URL, to a non-synced folder before using real photos.
- File deletion on SSDs or synced folders cannot guarantee physical erasure.
- The symlink-escape test cannot run on this machine.
- The httpx deprecation warning comes from Starlette's test client.
- mypy is pinned to 1.17.1 because of the Application Control restriction.
- The repository is not a git repository, so there is no version history for these changes.
- Low free disk space on C: affects the Next.js dev server.

---

## 9. Exact Commands to Run the Project

Run from the repository root in Windows PowerShell.

**Backend: first-time setup**

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

If mypy is blocked by Application Control:

```powershell
.\.venv\Scripts\python -m pip install --force-reinstall --no-binary mypy "mypy==1.17.1"
```

**Backend: create or upgrade the database, then start the API**

```powershell
.\.venv\Scripts\python -m app.cli db upgrade
```

```powershell
.\.venv\Scripts\python -m app.cli serve --reload
```

The API is at http://localhost:8000/api/v1 and the docs at http://localhost:8000/docs.

**Frontend** (second terminal, from the repository root)

```powershell
cd frontend
npm install
npm run dev
```

The app is at http://localhost:3000.

**Checks**

```powershell
cd backend; .\.venv\Scripts\python -m pytest; .\.venv\Scripts\ruff check .; .\.venv\Scripts\python -m mypy; .\.venv\Scripts\python -m app.cli db check
```

```powershell
cd frontend; npm run check; npm run build
```

---

## 10. Readiness Assessment for Step 3

| Step 3 need | Ready? | What already exists |
| --- | --- | --- |
| User and session storage | **Yes** | `users` (lower-case unique email, role, active flag) and `auth_sessions` tables migrated |
| Auth request and response schemas | **Yes** | `RegisterRequest`, `LoginRequest`, `UserRead` (password min length 10) |
| Inspection and vehicle storage | **Yes** | Tables, constraints, cascades; `VehicleCreate/Read`, `InspectionCreate/Read` |
| Image upload pipeline | **Yes** | `ImageIngestService` (validation, sanitisation, dedupe, compensation) tested end to end below HTTP |
| Routers | **Yes** | Empty `auth`, `vehicles`, `inspections`, `images`, `results`, `reports` routers already mounted |
| Error model | **Yes** | `UNAUTHENTICATED`/`FORBIDDEN` codes reserved; ownership failures planned as 404 |
| Frontend integration | **Yes** | Typed client with `credentials: "include"`, `ApiError`, and zod validation |
| Password hashing, cookie and CSRF design | **No** | To be implemented and tested in Step 3. A hashing library is not installed yet |
| Analysis endpoints | **Deferred** | Must return 503 `ANALYSIS_UNAVAILABLE` until a validated model is registered |

**Assessment:** the foundation is ready for Step 3. The schema, services, contracts, error handling, configuration and frontend client are in place and verified. Step 3 must add authentication and per-owner authorization **before** exposing any inspection, image or report route.

Recommended pre-Step-3 actions:
1. Free disk space on C:.
2. Move the storage directory outside OneDrive before handling real photos.
3. Initialise a git repository.
