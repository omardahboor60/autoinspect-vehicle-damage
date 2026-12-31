# AutoInspect AI — System Architecture (Proposed)

> **Document status:** Proposed architecture (Step 0), now partly implemented. §15 records what Steps 1–2 built and the **local-development adaptations** (SQLite instead of PostgreSQL, local disk instead of object storage, no Docker). Where §15 differs from earlier sections, §15 describes the current implementation. The earlier sections remain the target design.
> Tags follow `PROJECT_UNDERSTANDING.md`: **[R]** research report, **[E]** engineering recommendation, **[X]** open decision.
> The technology stack is an initial engineering preference **[E]**. It is **not** an experimentally validated model choice.

## 1. Guiding Principles [E]

1. **Separation of responsibilities.**
   - The frontend presents.
   - The backend API owns business rules, auth and persistence.
   - The inference worker owns ML execution.
   - The research code (`ml/`) owns training and evaluation.
   - The API process never imports PyTorch.
2. **No fabricated predictions.** Uploaded photographs are only ever analysed by registered, versioned models. If no model is active, the inspection says so explicitly.
3. **Traceability.** Every stored result can be traced to an image hash, model versions, a configuration and a code version.
4. **Fail closed.** Missing or uncertain outputs are shown as missing or uncertain. They are never filled with defaults.
5. **Simplicity first.** Use one database and one worker type. Add infrastructure (a message broker, separate microservices) only when there is a measured need.

## 2. High-Level View

```
┌────────────────────────┐   HTTPS (REST, /api/v1, JSON)   ┌─────────────────────────┐
│  Frontend (Next.js)    │ ─────────────────────────────► │  Backend API (FastAPI)  │
│  UI, routing, forms    │ ◄───────────────────────────── │  auth, inspections,     │
└────────────────────────┘     httpOnly cookie session    │  uploads, reports       │
                                                          └──────┬─────────┬────────┘
                                                                 │         │
                                                   SQLAlchemy    │         │ storage abstraction
                                                                 ▼         ▼
                                                ┌──────────────────┐ ┌──────────────────┐
                                                │ PostgreSQL       │ │ Object storage   │
                                                │ metadata, results│ │ images, masks,   │
                                                │ job queue table  │ │ PDFs, artifacts  │
                                                └────────▲─────────┘ └────────▲─────────┘
                                                         │ claim jobs         │ read images
                                                ┌────────┴────────────────────┴─────────┐
                                                │ Inference worker (Python + PyTorch)   │
                                                │ model registry → pipeline stages 1–5  │
                                                └───────────────────────────────────────┘

  ml/ (research repo area: dataset audit, training, evaluation, export)  ──► model artifacts + metrics → registry
```

## 3. Proposed Repository Layout [E]

```
AutoInspect-AI/
├─ docs/                    planning & research docs
├─ frontend/                Next.js app (TypeScript)
├─ backend/                 FastAPI app (API only — no torch)
│  ├─ app/api/v1/           routers
│  ├─ app/core/             config, security, errors, logging
│  ├─ app/db/               SQLAlchemy models, session, Alembic migrations
│  ├─ app/schemas/          Pydantic request/response models (= API contract)
│  ├─ app/services/         inspections, uploads, reports, storage
│  └─ tests/
├─ inference/               Python package: pipeline, stage interfaces, adapters, worker loop
│  ├─ autoinspect_inference/contracts.py   Pydantic result schemas shared with backend
│  └─ tests/
├─ ml/                      research: dataset audit, conversion, training, evaluation, notebooks
│  ├─ data/ (git-ignored)   raw & processed datasets
│  ├─ configs/              versioned training/eval configs
│  └─ reports/              evaluation outputs (generated, never hand-written)
├─ infra/                   docker-compose, env templates
└─ .env.example
```

`inference/autoinspect_inference/contracts.py` is the single definition of result schemas. The backend depends on this light, torch-free module for typing persisted results. The worker depends on the whole package.

## 4. Frontend Architecture [E]

| Concern | Proposal |
|---|---|
| Framework | Next.js (App Router) + TypeScript (strict) |
| Styling / UI | Tailwind CSS, shadcn/ui, Lucide icons, Motion for React (subtle transitions only, respects `prefers-reduced-motion`) |
| Theme | Dark navy/black base, blue primary, subtle cyan accent; design tokens as CSS variables; WCAG AA contrast |
| Data fetching | Typed API client generated from the backend OpenAPI schema (e.g. `openapi-typescript`) + TanStack Query for caching/polling |
| Forms | react-hook-form + zod (client validation mirrors, never replaces, server validation) |
| Auth on client | httpOnly cookies set by backend; Next.js middleware only redirects unauthenticated users — the backend remains the authority |
| Rendering | Marketing/research pages static; app pages client-rendered behind auth |

### Route map

| Route | Page | Notes |
|---|---|---|
| `/` | Landing | Clear statement of scope and limitations |
| `/research` | Research / About | Team, supervisor, methodology, datasets, limitations; metrics section shows **only** results from generated evaluation reports, otherwise "Not yet evaluated" |
| `/login`, `/register` | Authentication | |
| `/dashboard` | Dashboard | Counts and recent inspections from the user's own data |
| `/inspections/new` | New inspection | Vehicle info (optional) + multi-image upload |
| `/inspections` | History | Filter by status/date |
| `/inspections/[id]` | Results viewer | Per-image viewer with toggleable part/damage mask overlays, per-damage cards (part, class, confidence, ratio, severity, cost, status) |
| `/inspections/[id]/report` | Report | Rendered report snapshot + PDF download |
| `/settings` | Account | Profile, password, delete account/data |

### Mask visualization
Masks are delivered as compact encodings (see `AI_INTEGRATION_PLAN.md` §4) and drawn client-side onto a `<canvas>` overlay aligned to the displayed image; colors keyed by class, with legend, opacity slider, and per-instance highlight. No server-side baked overlays are needed for the viewer.

### Honest empty states (mandatory)
- No model active → "Automated analysis is not available yet. Your images are stored; no results have been generated."
- Severity not calibrated → show damage ratio, label severity "Not calibrated".
- Cost model unavailable / not estimable → "No estimate" with reason.
- **UI development fixtures** (for building components before models exist) live only in tests/Storybook-style dev pages, are visibly watermarked "SYNTHETIC FIXTURE", and are never attached to user uploads or stored in the inspection tables.

## 5. Backend Architecture [E]

| Concern | Proposal |
|---|---|
| Framework | FastAPI, Python 3.11+, Pydantic v2 |
| Persistence | SQLAlchemy 2.0 (typed ORM), Alembic migrations, PostgreSQL |
| Layers | `api` (routers, HTTP only) → `services` (business logic, transactions) → `db` (models/repositories) |
| API style | REST, JSON, prefix **`/api/v1`**; OpenAPI is the contract; breaking changes → `/api/v2` |
| Async work | Inference never runs in the request cycle. API enqueues a job; worker processes it |
| Job queue | **PostgreSQL-backed queue** (`inference_runs` rows with status, claimed via `SELECT … FOR UPDATE SKIP LOCKED`). Avoids Redis/Celery for project scale; swappable later behind a `JobQueue` interface |
| Config | `pydantic-settings`, env vars, `.env` for dev only, never committed |
| Logging | Structured JSON logs with request ID; no image content or secrets in logs |

### Core endpoints (contract sketch)

```
POST   /api/v1/auth/register | /auth/login | /auth/logout | /auth/refresh
GET    /api/v1/auth/me

POST   /api/v1/vehicles                    GET /api/v1/vehicles
POST   /api/v1/inspections                 GET /api/v1/inspections?status=&page=
GET    /api/v1/inspections/{id}            PATCH / DELETE /api/v1/inspections/{id}
POST   /api/v1/inspections/{id}/images     (multipart, one or more files)
DELETE /api/v1/inspections/{id}/images/{image_id}
GET    /api/v1/images/{image_id}/content   (authorized stream or short-lived signed URL)
POST   /api/v1/inspections/{id}/submit     → creates inference_run (queued) or 409 if no active models
GET    /api/v1/inspections/{id}/results    (latest completed run, structured)
POST   /api/v1/inspections/{id}/reports    → generate report snapshot
GET    /api/v1/inspections/{id}/reports    GET /api/v1/inspections/{id}/reports/{report_id}/pdf

GET    /api/v1/system/models               (active model versions + status; public-safe subset)
GET    /api/v1/health                      (liveness/readiness)
```

Admin-only (role `admin`): register/activate/retire model versions (Phase 7).

## 6. Database Architecture [E]

PostgreSQL in all environments (dev via Docker Compose) — not SQLite — so JSONB, enums, `SKIP LOCKED`, and constraints behave identically in dev and prod. UUID primary keys, `timestamptz` everywhere, Alembic for every schema change. Full entity design: `DATABASE_DESIGN.md`.

## 7. Image Storage Strategy [E]

- **Storage abstraction** (`StorageBackend` with `put/get/delete/signed_url`): local filesystem in dev, S3-compatible object storage (e.g. MinIO / cloud bucket) in deployment.
- **Keys are opaque**: `inspections/{inspection_id}/images/{image_id}.{ext}` — never user filenames in paths; original filename kept only as sanitized metadata.
- **Ingest pipeline** (synchronous, in API):
  1. Enforce size limit (e.g. configurable per-file and per-inspection) and count limit.
  2. Verify type by **decoding** (Pillow), not by extension/MIME header; accept JPEG/PNG/WebP (HEIC = open decision).
  3. Apply EXIF orientation, then **strip all metadata** (GPS, device serials) and re-encode → this sanitized image is the canonical stored image used for inference.
  4. Record width, height, byte size, **SHA-256** of the canonical image.
- **Derived artifacts**: thumbnails (generated), optional large mask files. Masks normally live in DB as RLE (small); see AI plan.
- **Access**: never public buckets. Served through an authorized endpoint or short-lived signed URL after an ownership check.
- **Deletion**: deleting an inspection deletes DB rows and storage objects (storage deletion via a tracked cleanup step so failures are retried).

## 8. Authentication Approach [E]

- **Backend-owned auth** (no third-party identity provider required for the project).
- Email + password; passwords hashed with **Argon2id**; minimum length policy; rate-limited login.
- **Short-lived access token** (JWT, ~15 min) + **rotating refresh token** (random, stored **hashed** in DB, revocable), both in `httpOnly`, `Secure`, `SameSite=Lax` cookies. Logout revokes refresh token.
- CSRF: SameSite cookies + double-submit token header for state-changing requests.
- Authorization: every inspection/image/report query is scoped by `owner_user_id`; object-level checks in the service layer (IDOR prevention). Roles: `user`, `admin`.
- Email verification / password reset: Phase 3 optional; requires an email provider decision.

## 9. Inspection Lifecycle [E]

```
 DRAFT ──(images uploaded & valid)──► READY ──submit──► QUEUED ──worker claims──► PROCESSING
   ▲                                    │                                           │
   └──────────── add/remove images ─────┘                ┌──────────────────────────┼──────────────────────┐
                                                         ▼                          ▼                      ▼
                                                     COMPLETED           PARTIALLY_COMPLETED            FAILED
                                                  (all images ok)      (≥1 image ok, ≥1 failed)    (no usable output)
 submit when no active model ──► 409 "ANALYSIS_UNAVAILABLE" (inspection stays READY; nothing fabricated)
```

- Status lives on `inference_runs`; the inspection shows the **latest run's** status. Re-running (e.g. after a new model version) creates a **new run**; old runs are kept for traceability.
- Image-level statuses: `UPLOADED → VALIDATED | REJECTED(reason)`; per run: `PENDING → PROCESSED | FAILED(error_code)`.
- Stage-level outcome per damage (association / severity / cost) has its own explicit status (`ASSIGNED | AMBIGUOUS | UNASSIGNED`, `ASSESSED | UNCALIBRATED | NOT_ASSESSABLE`, `ESTIMATED | MODEL_UNAVAILABLE | NOT_ESTIMABLE`).
- Reports are **immutable snapshots** of a specific run; regenerating creates a new report version.
- Worker robustness: heartbeat + timeout → stale `PROCESSING` runs are reset/failed; bounded retries for transient errors only.

## 10. AI Inference Integration Boundaries [E]

| Boundary | Rule |
|---|---|
| `ml/` → registry | Training produces an artifact + class map + evaluation report; registering it records hashes and metrics **copied from the generated evaluation report** (never typed by hand). |
| Worker ↔ models | Each stage implements a typed interface (`PartSegmenter`, `DamageSegmenter`, `Associator`, `SeverityAssessor`, `CostEstimator`). Concrete adapters wrap whichever framework is chosen experimentally. |
| Worker ↔ DB | Worker writes results using the shared Pydantic contracts → SQLAlchemy rows in one transaction per image. |
| API ↔ worker | Only via DB job rows + storage. No direct calls, no shared in-memory state. |
| Frontend ↔ AI | None. Frontend sees only API results. |

Details in `AI_INTEGRATION_PLAN.md`.

## 11. Error Handling [E]

- **API error format**: RFC 9457 Problem Details (`application/problem+json`) with stable machine-readable `code` (e.g. `IMAGE_UNDECODABLE`, `FILE_TOO_LARGE`, `ANALYSIS_UNAVAILABLE`, `NOT_FOUND`, `FORBIDDEN`), human message, request ID.
- Validation errors → 422 with field paths; ownership violations → 404 (don't leak existence).
- Unhandled exceptions → generic 500 + logged with request ID; no stack traces to clients.
- **Worker errors** are recorded on the run/image (`error_code`, sanitized `error_detail`), never swallowed; a failed stage does not produce downstream values (e.g. no severity without a valid association).
- Frontend: error boundaries per route, toast for transient errors, inline field errors, retry for idempotent GETs.

## 12. Security and Privacy [E] (aligned with [R] Ethical Considerations)

- **Vehicle images are sensitive**: they may show license plates, faces, homes, locations. EXIF stripped on ingest; images private by default; per-user isolation; deletion supported (account deletion removes all user data).
- Plate/face blurring before storage or display: **open decision [X/E]** (improves privacy; might affect model inputs — blur only display copies if adopted).
- Images and user data are **not** reused for training without explicit, separate consent (out of scope by default).
- OWASP basics: input validation, upload limits, decode-verify images (decompression-bomb limits), parameterized queries via ORM, strict CORS (frontend origin only), security headers (CSP, HSTS in prod), rate limiting on auth and upload, dependency scanning.
- Secrets only via environment/secret store; `.env` never committed.
- Disclaimers in UI and PDF: preliminary decision support, not a quotation, not a safety/roadworthiness/insurance determination **[R]**.
- Data is kept until its owner deletes it; nothing is deleted automatically. The final retention
  period is to be decided with the supervisor **[X]** (`OPERATIONS.md`).

## 13. Local Development and Future Deployment [E]

### Local (Windows host)
- `infra/docker-compose.yml`: **PostgreSQL** (+ optional MinIO). Backend and frontend can run natively (`uvicorn --reload`, `next dev`) or in containers.
- Inference worker runs as a separate process; CPU is acceptable for development; GPU optional.
- Seed scripts create a local admin user; **no seed data contains predictions**.
- Quality gates: ruff + mypy + pytest (Python), ESLint + tsc + Vitest/Playwright (frontend), pre-commit hooks.
- Training (`ml/`) likely needs a GPU (local or cloud notebook, e.g. Colab/Kaggle) **[X: compute availability]**; environment and seeds recorded per run.

### Deployment (later, Phase 8)
- Containers: `frontend`, `api`, `worker`, managed PostgreSQL, object storage.
- Worker can scale independently; GPU host optional depending on measured latency.
- CI: lint, type-check, tests, migration check, image build.
- PDF rendering: `fpdf2` with `uharfbuzz` (joined Arabic letters) and the bundled DejaVu fonts. It needs no native programs on Windows. The PDF is drawn from the stored snapshot at download time and is not saved, so deleting a photo also removes it from later downloads.

## 14. Implemented vs Proposed

| Item | Status |
|---|---|
| Frontend (§4) | **Implemented (Step 1)**: all routes, honest empty states, typed API client and live backend status (Step 2) |
| Backend foundation (§5): FastAPI, config, errors, layers, `/api/v1/health`, `/health/ready`, `/system/status` | **Implemented (Step 2)** |
| Database schema (§6, `DATABASE_DESIGN.md`) | **Implemented (Step 2)** on SQLite via Alembic (see §15) |
| Image ingest and storage abstraction (§7) | **Implemented (Step 2)**; exposed over HTTP behind auth in Step 3 |
| Authentication (§8), vehicles, inspection CRUD, photo upload/download, frontend integration | **Implemented and tested (Step 3)**, with the adaptations in §16 |
| Analysis request (§9 `submit`) | Queues a run for the worker (`backend/app/worker.py`). Answers `503 ANALYSIS_UNAVAILABLE` until trained part and damage models are active |
| Job queue / inference worker (§5, §10) | **Not implemented.** AI contracts defined (`backend/app/schemas/ai.py`) |
| Trained models | **None exist** |
| Datasets in repository | **None present; not audited** (`ml/` holds the structure only) |
| Severity thresholds / cost data | **Do not exist** |

## 15. Step 2 Local-Development Adaptation (implemented)

**Why.** The project is developed on a single Windows machine with no Docker, PostgreSQL server or hosted storage. Step 2 therefore adapts the infrastructure (not the methodology) as follows.

```
Next.js frontend (localhost:3000)
        │  REST /api/v1, JSON; CORS allow-list (localhost:3000 only)
        ▼
FastAPI backend (localhost:8000)  ── app/api → app/services → app/repositories → SQLAlchemy
        │                                            │
        ▼                                            ▼
SQLite  backend/data/autoinspect.db        Local disk backend/data/uploads/ (private)
(Alembic migrations, WAL, FKs on)          via StorageBackend protocol (S3-compatible later)
```

| Area | Target design (§5–§7, §13) | Step 2 implementation |
|---|---|---|
| Database | PostgreSQL in all environments via Docker | **SQLite** file, same SQLAlchemy models and Alembic migration. Portable types (`DATABASE_DESIGN.md` §6). The PostgreSQL path is documented |
| Job queue | `SKIP LOCKED` on `inference_runs` | Table exists. No worker yet. SQLite has no `SKIP LOCKED`: single-worker atomic claim planned (`DATABASE_DESIGN.md` §6.1) |
| Object storage | MinIO / S3 | `LocalFileStorage` behind the `StorageBackend` protocol. Atomic writes, validated opaque keys, traversal-safe, never statically served |
| `infra/docker-compose.yml` | PostgreSQL + MinIO | **Not created** (not needed) |
| Seed admin user (§13) | proposed | **Not created**: no default credentials exist |
| Shared contracts (§3: `inference/autoinspect_inference/contracts.py`) | separate package | Lives in `backend/app/schemas/ai.py` (torch-free) for now. It can move into the `inference/` package unchanged when the worker is created |
| Error format (§11) | RFC 9457 | Implemented (`backend/app/core/errors.py`). Validation errors never echo input |
| Research datasets | `ml/data/` (git-ignored) | `ml/` structure created. Dataset locations are configured with `AUTOINSPECT_CAR_PARTS_DATASET_DIR` / `AUTOINSPECT_VEHIDE_DATASET_DIR`. The API never reads or modifies them |

**Unchanged principles.** The API process never imports PyTorch. Nothing is fabricated: every pipeline stage reports `model_unavailable` / `not_calibrated` until an active, registered model version exists. Uploads are private and EXIF/GPS-stripped. Authentication is the authority for private data (Step 3, §16).

**Privacy note.** The repository currently lives in a OneDrive-synced folder, so `backend/data/` may be uploaded to the cloud. Before handling real vehicle photos, set `AUTOINSPECT_STORAGE_DIR` (and optionally the database path) to a non-synced folder.

## 16. Step 3 Authentication and Data Access (implemented)

```
Browser (Next.js, localhost:3000)
  │  fetch(credentials: "include") + X-Requested-With; unsafe methods also X-CSRF-Token
  │  cookies: autoinspect_access (Path=/api, 15 min) · autoinspect_refresh (Path=/api/v1/auth, ≤ 7 days)
  ▼
FastAPI middleware: request id → size limit (413) → Origin / Sec-Fetch-Site check (403) → CORS
  ▼
Dependencies: CurrentAuth (session row loaded on every request) · CsrfAuth (+ X-CSRF-Token)
  ▼
Services (AuthService, InspectionService) → repositories with owner_user_id filters → SQLite
  ▼
Private storage (photos streamed by an owner-checked endpoint; never static)
```

| Area | Target design (§8) | Step 3 implementation and reason |
|---|---|---|
| Password hashing | Argon2id | **Argon2id** (`argon2-cffi` defaults: m = 64 MiB, t = 3, p = 4), rehash on login. Unknown emails verify against a dummy hash so timing does not reveal accounts |
| Access token | JWT, ~15 min | **Opaque signed token** `session_id.expiry.HMAC-SHA256` (15 min). Not a JWT: it carries no claims beyond the session id, and the session row is still checked on every request, so logout/revocation is immediate. No JWT library needed |
| Refresh token | random, hashed, rotating, revocable | As designed: 32 random bytes, SHA-256 stored in `auth_sessions.refresh_token_hash`; each refresh revokes the row and creates a new one with the **same absolute expiry** (7 days). Re-use of a rotated token after a 30 s grace (parallel tabs) revokes **all** of the user's sessions |
| Cookies | `httpOnly`, `Secure`, `SameSite=Lax` | `HttpOnly` both; `SameSite=Lax` (access) and `SameSite=Strict` (refresh, narrow path). `Secure` automatically in production (forced there); off for local `http://` |
| CSRF | SameSite + double-submit header | SameSite cookies **plus** an Origin / `Sec-Fetch-Site` check on every unsafe `/api` request **plus** a session-bound token `HMAC("csrf", session_id)` required in `X-CSRF-Token` on authenticated unsafe routes. The token is returned in JSON bodies and kept in memory only (not a readable cookie). Pre-session endpoints require `X-Requested-With` (forces a CORS preflight) |
| Rate limiting | on login | In-memory sliding windows: 5 failed logins per email and 20 per IP per 15 min; 10 registrations per IP per hour. Per process, which suits the single-process local deployment; a shared store is needed for multiple workers |
| Authorization | owner-scoped queries | Every repository query for vehicles, inspections and photos filters by `owner_user_id`; inaccessible ids → `404`. Admins have **no** bypass and the role cannot be chosen at registration |
| Signing key | env / secret store | `AUTOINSPECT_SECRET_KEY` (≥ 32 chars, required in production); in development a random key is generated once into a git-ignored file. Loaded lazily, so importing the app writes nothing |
| Email verification / reset | optional | Not implemented (needs an email provider decision) |

**Inspection lifecycle in Step 3.** Clients can only move an inspection between `draft` and
`ready` (`ready` requires ≥ 1 photo). Photos can be added or removed only in `draft`.
`queued`/`processing`/`completed`/... come only from the future worker. The analysis request
answers **503** `ANALYSIS_UNAVAILABLE` (rather than the 409 sketched in §9) because the
condition is a missing server capability, not a conflict with the inspection's state.

**Idempotent creation.** `POST /vehicles` and `POST /inspections` accept an optional
client-generated UUID. A retry with the same id returns the existing record (`200`), so a lost
response never creates a duplicate inspection; an id owned by another account returns `409`.

**Deletion order.** Rows are deleted and committed first, then files. A file that cannot be
removed is reported (`pending_cleanup_files`) and becomes an orphan: unreferenced, never served,
and removed by `python -m app.cli storage orphans --delete`. The orphan scan only considers keys
matching the application's own key format and older than one hour, so unrelated files and
in-flight uploads are never touched. Deleting a vehicle keeps its inspections (`ON DELETE SET
NULL`). Deleting an account removes all of the user's rows and files.

**Frontend.** A `SessionProvider` restores the session with `GET /auth/me` on load (one silent
refresh if the access cookie expired), keeps the CSRF token in memory, and returns to sign-in
when a refresh fails. The application shell renders protected pages only for an authenticated
session and remounts them per user, so no previous user's data stays in memory. This is
convenience only: the API enforces every rule. Private photos are fetched with credentials and
displayed via short-lived object URLs.