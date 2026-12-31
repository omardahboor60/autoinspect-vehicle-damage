# AutoInspect AI — API Contracts

> **Document status:** Step 3. The endpoints in §2 and §4 are **implemented and tested**;
> §7 lists the endpoints still planned. The source of truth for implemented endpoints is the
> generated OpenAPI document at `http://localhost:8000/api/v1/openapi.json` (UI at `/docs`).

## 1. Conventions

| Topic | Rule |
| --- | --- |
| Base URL | `http://localhost:8000` (local). All endpoints use the prefix **`/api/v1`**. Breaking changes go to `/api/v2` |
| Format | JSON (`application/json`). UTF-8 |
| IDs | UUID strings |
| Timestamps | ISO 8601 with UTC offset, e.g. `2026-12-21T11:40:00Z` |
| Request ID | Clients may send `X-Request-ID` (8–64 chars `[A-Za-z0-9._-]`). The server echoes it or generates one. It is returned in the header and in every error body |
| Caching | `/api/*` responses carry `Cache-Control: no-store`, except photo bytes (`private, max-age=300` + `ETag`, see §4.4) |
| Authentication | HttpOnly cookies set by the API (§4.1). Browsers must send requests with credentials (`fetch(..., { credentials: "include" })`) |
| CSRF | `POST`/`PUT`/`PATCH`/`DELETE` require an allowed `Origin` (when sent) and no `Sec-Fetch-Site: cross-site`. Authenticated ones also require `X-CSRF-Token`; sign-in endpoints require `X-Requested-With` |
| Request size | Bodies larger than the upload limit + 256 KiB are refused with `413` before being read |
| CORS | Only the origins in `AUTOINSPECT_CORS_ORIGINS` (default `http://localhost:3000`, `http://127.0.0.1:3000`). Wildcards are rejected at startup. CORS is **not** authentication |
| Security headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-site`, `Permissions-Policy` |

## 2. Health and status endpoints (public)

### `GET /api/v1/health` — liveness

Does not touch the database. `200`:

```json
{ "status": "ok", "service": "AutoInspect AI API", "version": "0.3.0", "time": "2026-12-21T11:40:00Z" }
```

### `GET /api/v1/health/ready` — readiness

`200` when everything is ready, `503` otherwise (same body shape):

```json
{
  "status": "ready",
  "checks": [
    { "name": "database",   "status": "ok", "detail": "Database reachable." },
    { "name": "migrations", "status": "ok", "detail": "Schema is at the latest migration." },
    { "name": "storage",    "status": "ok", "detail": "Image storage is writable." }
  ]
}
```

If the SQLite file does not exist, the database check fails with
`"Database not initialised. Run: alembic upgrade head"`. The API does **not** create the file.

### `GET /api/v1/system/status` — features and pipeline

Also contains `queue`: `{waiting, processing, oldest_waiting_since}`, or `null` when the database cannot be read.

Public-safe. It contains no file paths, secrets or user data.

```json
{
  "service": "AutoInspect AI API",
  "version": "0.3.0",
  "api_version": "v1",
  "environment": "development",
  "time": "2026-12-21T11:40:00Z",
  "database": { "dialect": "sqlite", "reachable": true, "migration_revision": "0002",
                "migration_head": "0002", "up_to_date": true },
  "storage": { "backend": "local", "writable": true },
  "features": [
    { "key": "authentication",        "state": "available",       "detail": "…" },
    { "key": "inspection_management", "state": "available",       "detail": "…" },
    { "key": "image_upload",          "state": "available",       "detail": "…" },
    { "key": "image_processing",      "state": "available",       "detail": "…" },
    { "key": "automated_analysis",    "state": "unavailable",     "detail": "…" },
    { "key": "reports",               "state": "available",       "detail": "…" }
  ],
  "pipeline": [
    { "key": "part_segmentation",   "label": "…", "status": "model_unavailable", "model_version": null, "detail": "…" },
    { "key": "damage_segmentation", "label": "…", "status": "model_unavailable", "model_version": null, "detail": "…" },
    { "key": "association",         "label": "…", "status": "not_calibrated",    "model_version": null, "detail": "…" },
    { "key": "severity",            "label": "…", "status": "not_calibrated",    "model_version": null, "detail": "…" },
    { "key": "repair_cost",         "label": "…", "status": "model_unavailable", "model_version": null, "detail": "…" },
    { "key": "report",              "label": "…", "status": "available",         "model_version": null, "detail": "…" }
  ],
  "notice": "Research prototype. …"
}
```

A stage is `available` **only** when an `active` row exists in `model_versions` for its task.
`model_version` is then non-null. No rows are seeded, so every model stage is unavailable today.
The `report` stage is the exception: the application writes it, so it needs no model.

## 3. Errors (RFC 9457 Problem Details)

Every error uses `Content-Type: application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Resource not found",
  "status": 404,
  "code": "NOT_FOUND",
  "detail": "Not Found",
  "instance": "/api/v1/does-not-exist",
  "request_id": "3f2a…"
}
```

| Code | HTTP | Meaning |
| --- | --- | --- |
| `VALIDATION_ERROR` | 422 | `errors: [{loc, msg, type}]`. Submitted values are **not** echoed |
| `NOT_FOUND` | 404 | Unknown route or resource, **or a resource owned by another user** (existence is not revealed) |
| `METHOD_NOT_ALLOWED` | 405 | |
| `UNAUTHENTICATED` | 401 | No valid session. Sent with `WWW-Authenticate` |
| `SESSION_EXPIRED` | 401 | The access cookie expired: call `POST /auth/refresh` once, then retry |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password (same response for unknown emails), wrong password on account deletion, or an invalid refresh token |
| `ACCOUNT_DISABLED` | 403 | Inactive account |
| `CSRF_FAILED` | 403 | Missing/invalid `X-CSRF-Token`, disallowed `Origin`, cross-site request, or missing `X-Requested-With` on sign-in endpoints |
| `FORBIDDEN` | 403 | Reserved |
| `EMAIL_TAKEN` | 409 | Registration with an existing email (case-insensitive) |
| `ID_CONFLICT` | 409 | A client-supplied id is already used by another account |
| `INSPECTION_NOT_EDITABLE` | 409 | Photos can be added or removed only while the inspection is `draft` |
| `IMAGE_LIMIT_REACHED` | 409 | The inspection already has the maximum number of photos |
| `INSPECTION_HAS_NO_IMAGES` | 409 | Marking `ready` requires at least one photo |
| `WEAK_PASSWORD` | 422 | Password policy not met; `detail` says which rule |
| `TOO_MANY_ATTEMPTS` | 429 | Login or registration throttled. `Retry-After` header and `retry_after` field (seconds) |
| `CONFLICT`, `IMAGE_DUPLICATE` | 409 | |
| `FILE_TOO_LARGE`, `IMAGE_TOO_MANY_PIXELS` | 413 | Upload limits |
| `IMAGE_UNSUPPORTED_FORMAT` | 415 | Not JPEG/PNG/WebP (detected from content) or animated |
| `FILE_EMPTY`, `IMAGE_UNDECODABLE`, `IMAGE_DIMENSIONS_OUT_OF_RANGE` | 422 | |
| `ANALYSIS_UNAVAILABLE` | 503 | Analysis was requested but no validated model is active. Nothing is fabricated |
| `STORAGE_ERROR` | 500 | Storage failure. The client sees only the generic title; details are logged server-side |
| `INTERNAL_ERROR` | 500 | Generic message plus request ID. No stack trace or internal detail |

## 4. Account and inspection endpoints (authenticated)

All routes below are under `/api/v1`. Unless stated otherwise they require a valid session
(`401 UNAUTHENTICATED` / `SESSION_EXPIRED` otherwise), and every state-changing route requires
the `X-CSRF-Token` header (`403 CSRF_FAILED` otherwise). Every query is scoped to the signed-in
owner; another user's resource answers `404 NOT_FOUND`. Malformed UUIDs answer `422`.

### 4.1 Authentication

| Method & path | Body | Success | Notes |
| --- | --- | --- | --- |
| `POST /auth/register` | `{email, password, full_name}` | `201` `SessionResponse` + cookies | Needs `X-Requested-With`. Email trimmed and lower-cased; unique case-insensitively (`409 EMAIL_TAKEN`). Role is always `user`; unknown fields such as `role` are rejected (`422`). Password policy → `422 WEAK_PASSWORD`. `429` after 10 per IP per hour |
| `POST /auth/login` | `{email, password}` | `200` `SessionResponse` + cookies | Needs `X-Requested-With`. `401 INVALID_CREDENTIALS` for wrong password **and** unknown email (constant-time dummy hash). `403 ACCOUNT_DISABLED`. `429 TOO_MANY_ATTEMPTS` after 5 failures per email or 20 per IP in 15 min |
| `POST /auth/refresh` | — (refresh cookie) | `200` `SessionResponse` + rotated cookies | Needs `X-Requested-With`. Old refresh token revoked; absolute session expiry unchanged. Reuse of a rotated token after 30 s revokes **all** the user's sessions |
| `POST /auth/logout` | — | `204`, cookies cleared | Needs `X-Requested-With`. Revokes the server-side session (also works with an expired access cookie) |
| `POST /auth/logout-all` | — | `204`, cookies cleared | Revokes every session of the user |
| `GET /auth/me` | — | `200` `SessionResponse` | Restores the UI after a page reload (fresh `csrf_token`) |
| `PATCH /auth/me` | `{full_name}` | `200` `UserRead` | |
| `POST /auth/change-password` | `{current_password, new_password}` | `204` | `401 INVALID_CREDENTIALS` if the current password is wrong. Other sessions are revoked |
| `DELETE /auth/me` | `{password}` | `200` `DeletionReport` | Deletes the account, vehicles, inspections and photo files; signs out |

```json
// SessionResponse
{
  "user": { "id": "…", "email": "ana@example.com", "full_name": "Ana", "role": "user", "created_at": "…" },
  "csrf_token": "…",                       // send as X-CSRF-Token; keep in memory only
  "access_expires_at": "2026-12-21T12:15:00Z",
  "session_expires_at": "2026-12-28T12:00:00Z"
}
```

Cookies (never readable by JavaScript):

| Cookie | Path | Lifetime | Attributes |
| --- | --- | --- | --- |
| `autoinspect_access` | `/api` | 15 min | `HttpOnly; SameSite=Lax`; `Secure` in production |
| `autoinspect_refresh` | `/api/v1/auth` | until the session's absolute expiry (7 days) | `HttpOnly; SameSite=Strict`; `Secure` in production |

Password policy: 10–128 characters; at least one letter and one digit or symbol; not a single
repeated character; not a common password; must not contain the email address or its local part.

### 4.2 Vehicles

| Method & path | Success | Notes |
| --- | --- | --- |
| `POST /vehicles` | `201` `VehicleRead` (`200` when the same `id` already exists for this user) | Body `{id?, make?, model?, year?, body_type?, nickname?}`; all optional. `id` (UUID) makes retries idempotent; `409 ID_CONFLICT` if another user owns it. No VIN, plate or document fields (unknown fields → `422`) |
| `GET /vehicles` | `200` `{items: VehicleRead[], total}` | Newest first |
| `GET /vehicles/{id}` | `200` `VehicleRead` | |
| `PATCH /vehicles/{id}` | `200` `VehicleRead` | Only the fields sent are changed; `null` clears a field |
| `DELETE /vehicles/{id}` | `204` | Inspections are **kept** and unlinked (`vehicle_id = null`) |

`VehicleRead`: `{id, make, model, year, body_type, nickname, created_at, updated_at, inspection_count}`.
Limits: make/model ≤ 80, body type ≤ 40, nickname ≤ 120 characters, year 1886–2100.

### 4.3 Inspections

| Method & path | Success | Notes |
| --- | --- | --- |
| `POST /inspections` | `201` `InspectionRead` (`200` for a repeated `id`) | Body `{id?, title?, notes?, vehicle_id?, vehicle?}`. `vehicle` creates a vehicle inline (not duplicated on retry); sending both `vehicle_id` and `vehicle` → `400`. Unknown/foreign `vehicle_id` → `404`. Default title `"Untitled inspection"`. Always created as `draft` |
| `GET /inspections` | `200` `InspectionPage` | Query: `page` (≥ 1), `page_size` (1–100, default 10), `q` (≤ 100 chars; case-insensitive match on title, notes, vehicle make/model/nickname; `%`/`_` are literal), `status` (`draft`/`ready`/`archived`), `sort` (`newest` default, `oldest`, `updated`) |
| `GET /inspections/stats` | `200` `{total, draft, ready, archived, images, vehicles, analyses_in_progress, analyses_completed, analyses_failed}` | Real counts for the dashboard. Analyses are counted once per inspection, by the latest one |
| `GET /inspections/{id}` | `200` `InspectionRead` | Includes the vehicle and all photos |
| `PATCH /inspections/{id}` | `200` `InspectionRead` | `{title?, notes?, vehicle_id?, status?}`. `status` may only be `draft` or `ready`; `ready` needs ≥ 1 photo (`409 INSPECTION_HAS_NO_IMAGES`). Analysis states can never be set by clients |
| `DELETE /inspections/{id}` | `200` `DeletionReport` | Deletes rows (photos, any runs/results/reports) and then the files |
| `POST /inspections/{id}/analysis` | `202` `InferenceRunSummary` | Queues a run for the worker. A run that is not finished is returned instead of a second one. The inspection must be `ready` (`409 INSPECTION_NOT_READY`). **`503 ANALYSIS_UNAVAILABLE`** after the ownership check while no trained part and damage models are active (the case today), with `detail`: *"Automated damage analysis is not available yet. Your inspection and photographs have been saved successfully."* Nothing is created then |
| `GET /inspections/{id}/results` | `200` `AnalysisResults` | Latest run: `{run, score_thresholds, model_versions, images}`; `run` is `null` before the first request. `images` holds one `ImageAnalysisResult` per processed or failed photo |
| `POST /inspections/{id}/reports` | `201` `ReportRead` (`200` with the latest report when nothing changed) | Stores a fixed `ReportSnapshot` of the latest analysis as a new version. `409 REPORT_NOT_AVAILABLE` until an analysis has finished |
| `GET /inspections/{id}/reports` | `200` `{items, total}` | Newest version first |
| `GET /inspections/{id}/reports/{report_id}/pdf` | `200` `application/pdf` | Attachment `autoinspect-report-<id>-v<n>.pdf`, `Cache-Control: private, no-store`. Drawn from the snapshot; a photo deleted since then is left out |

```json
// InspectionRead
{
  "id": "…", "title": "Rear bumper", "notes": null, "status": "draft",
  "vehicle_id": "…", "vehicle": { /* VehicleRead */ },
  "created_at": "…", "updated_at": "…",
  "image_count": 1, "images": [ /* InspectionImageRead */ ],
  "latest_run_status": null,   // queued | processing | completed | partially_completed | failed
  "max_images": 20
}
// InspectionPage
{ "items": [ { "id": "…", "title": "…", "status": "ready", "vehicle": { … }, "image_count": 2,
               "cover_image_id": "…", "cover_thumbnail_url": "/api/v1/inspections/…/content?variant=thumbnail",
               "created_at": "…", "updated_at": "…" } ],
  "total": 12, "page": 1, "page_size": 10, "pages": 2 }
// DeletionReport
{ "id": "…", "removed_files": 4, "pending_cleanup_files": 0 }
```

`pending_cleanup_files > 0` means the database change was committed but some files could not be
removed yet (e.g. locked). They are unreferenced and are removed by
`python -m app.cli storage orphans --delete`.

### 4.4 Photos

| Method & path | Success | Notes |
| --- | --- | --- |
| `POST /inspections/{id}/images` | `201` `InspectionImageRead` | `multipart/form-data`: `file` (required), `declared_view` (optional: `front`, `front_left`, `front_right`, `left`, `right`, `rear`, `rear_left`, `rear_right`, `close_up`). Draft only (`409 INSPECTION_NOT_EDITABLE`); limit 20 (`409 IMAGE_LIMIT_REACHED`); validation errors as in §3 |
| `GET /inspections/{id}/images` | `200` `{items, total, max_images}` | |
| `GET /inspections/{id}/images/{image_id}` | `200` `InspectionImageRead` | |
| `GET /inspections/{id}/images/{image_id}/content` | `200` image bytes | `?variant=thumbnail` for the JPEG thumbnail. Headers: `Cache-Control: private, max-age=300`, `ETag`, `Vary: Cookie`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline`. `If-None-Match` → `304` |
| `DELETE /inspections/{id}/images/{image_id}` | `200` `DeletionReport` | Draft only |

`InspectionImageRead`: `{id, original_filename, content_type, width, height, size_bytes, sha256,
declared_view, status, uploaded_at, content_url, thumbnail_url}`. The filename is sanitised
display text only; storage keys and filesystem paths are never returned. There is no static
file route (`/uploads/...` answers `404`).
## 5. AI result contracts (`backend/app/schemas/ai.py`)

These are torch-free Pydantic models shared by the API and the analysis worker. The
validation rules encode the research constraints:

| Contract | Key rules |
| --- | --- |
| `RleMask` | COCO RLE (`size = (H, W)` of the canonical image, column-major `counts`) |
| `Instance` / `PartInstance` / `DamageInstance` | `confidence ∈ [0, 1]` (model score, not a calibrated probability). `area_px ≤ H·W`. `bbox` within the frame |
| `Association` | `part_ref` set **iff** `status = assigned`. Ambiguous or unassigned results need a `reason`. Candidates are kept |
| `damage_ratio()` | `Area(D ∩ P) / Area(P)`. Returns `None` for a degenerate part mask |
| `SeverityResult` | `severity` (minor/moderate/severe) only when `status = assessed` **and** a calibrated `severity_config_version_id` is given. `uncalibrated` still reports the ratio. `not_assessable` needs a reason |
| `CostResult` | An amount only when `status = estimated`, with currency (ISO 4217), cost model version and exact features. Otherwise a reason is required and no amount is allowed |
| `ImageAnalysisResult` | Only `processed` images may carry predictions. `failed` requires `error_code`. Masks must match the image resolution. References must stay within the same image |
| `PipelineStage` | `available` ⇔ backed by an active `ModelVersionInfo` (except `report`) |
| `ReportSnapshot` | Per-image findings, at least one disclaimer, **no cross-image totals** (U17) |

No thresholds, calibration values or prices exist in the code.

## 6. Frontend client

`frontend/src/lib/api/` contains:

- `config.ts`: `NEXT_PUBLIC_API_BASE_URL`; when unset, the page's own host name on port 8000
  (cookies are SameSite, so the host names must match).
- `schemas.ts`: zod mirrors of these responses. Payloads are validated before use.
- `client.ts`: `apiRequest()` (JSON), `apiBlob()` (private photos as object URLs) and
  `apiUpload()` (XHR with upload progress). All send credentials and `X-Requested-With`; unsafe
  methods send the in-memory `X-CSRF-Token`. A `401` triggers **one** shared
  `POST /auth/refresh` and a retry; if the refresh fails the session-ended listeners fire and
  the UI returns to sign-in. A `403 CSRF_FAILED` re-reads the token via `GET /auth/me` once.
- `endpoints.ts`: typed wrappers for every endpoint above.
- `use-api.ts`, `use-backend-status.ts`: small data hooks.
