# AutoInspect AI — Step 3 Implementation Report

**Step:** Authentication, vehicle inspection management and full-stack integration
**Date:** 2026-12-21
**Environment:** Windows 11, Python 3.14.4 (venv), Node.js 24.11.1, Next.js 16.5.3, SQLite
**Rule for this report:** only results that were actually executed are reported as passing.

---

## 1. Executive summary

Step 3 turns the Step 2 foundation into a working, private, multi-user application that runs
entirely on the local machine:

- **Accounts and sessions:** registration and sign-in with Argon2id password hashing,
  server-side sessions in the existing `auth_sessions` table, HttpOnly cookies with a short-lived
  access token and a rotating, revocable refresh token, layered CSRF protection, login and
  registration throttling, profile and password management, sign-out everywhere and account
  deletion.
- **Inspection management:** owner-scoped CRUD for vehicles and inspections, a `draft`/`ready`
  lifecycle, paginated history with search, status filter and sorting, dashboard statistics,
  and idempotent (retry-safe) creation.
- **Photos:** private uploads through the Step 2 validation pipeline (content-based format
  detection, size/pixel/dimension limits, EXIF/GPS removal, orientation, thumbnails, SHA-256
  duplicate detection), owner-checked delivery with private caching, safe deletion and a
  maintenance command for files that could not be removed.
- **Frontend integration:** every application page (login, register, dashboard, new
  inspection, history, inspection detail, settings) now uses the real API, without changing the
  approved design.
- **AI honesty:** no inference exists. `POST /inspections/{id}/analysis` always answers
  `503 ANALYSIS_UNAVAILABLE`, and the UI shows: *"Automated damage analysis is not available
  yet. Your inspection and photographs have been saved successfully."*

**Verification (all executed):** backend 190 passed / 1 skipped (Windows symlink permission);
ruff, ruff format, strict mypy and `alembic check` clean. Frontend TypeScript, ESLint, Prettier
and production build clean. Playwright: 8 of 8 end-to-end tests passed against a real backend.

**No database schema change was needed:** the 14 tables of migration `0001` were reused.
**Git is not installed** on this machine, so no repository was initialised and nothing was
committed (§13).

## 2. Files created and modified

Dates/times come from the file system (Git is not available). Generated folders
(`node_modules`, `.venv`, `.next*`, caches, `test-results`) are excluded.

### Backend (`backend/`)

| File | Change |
| --- | --- |
| `app/core/config.py` | Modified: auth, session, cookie, throttling, backup, orphan and photo-limit settings; production validation (secret key required, `Secure` cookies enforced) |
| `app/core/passwords.py` | **New:** password policy and Argon2id hashing/verification/rehash |
| `app/core/tokens.py` | **New:** cookie names, refresh tokens (random + SHA-256), signed access tokens, session-bound CSRF tokens, signing-key loading |
| `app/core/rate_limit.py` | **New:** in-memory sliding-window limiter |
| `app/core/security.py` | Modified: unsafe-method Origin/`Sec-Fetch-Site` check and early `413` in the request middleware |
| `app/core/errors.py` | Modified: auth, CSRF, throttling, lifecycle and id-conflict errors; `Retry-After`/`WWW-Authenticate` headers; 5xx details no longer sent to clients |
| `app/repositories/identity.py` | **New:** users and auth sessions |
| `app/repositories/inspection_images.py`, `__init__.py` | Rewritten: owner-scoped vehicles, inspections (search/filter/sort/paginate/stats) and photos |
| `app/schemas/resources.py` | Rewritten: auth, vehicle, inspection, photo, page, stats and deletion schemas |
| `app/storage/base.py`, `local.py`, `__init__.py` | Modified: `list_keys()` (valid application keys only) for orphan detection |
| `app/services/auth_service.py` | **New:** register, login, refresh/rotation/reuse detection, authenticate, logout(-all), profile, password change, deletion check |
| `app/services/inspection_service.py` | **New:** vehicles, inspections, photos, analysis stub (503), account data purge |
| `app/services/file_cleanup.py` | **New:** post-commit file purge and orphan scan |
| `app/services/system_status.py` | Modified: feature states for Step 3 |
| `app/api/deps.py` | Rewritten: signing key, auth/CSRF dependencies, service wiring |
| `app/api/v1/auth.py`, `vehicles.py`, `inspections.py`, `images.py`, `inference.py`, `__init__.py` | **New routes** (routers existed empty in Step 2) |
| `app/main.py` | Modified: lazy signing key, limiters, CORS headers (`X-CSRF-Token`, `X-Requested-With`), middleware order |
| `app/cli.py` | Modified: `storage orphans [--delete] [--min-age]`, configurable backup directory |
| `app/__init__.py`, `pyproject.toml` | Version 0.3.0; added `argon2-cffi` and `python-multipart` |
| `.env.example`, `README.md` | Updated |
| `tests/conftest.py` | Modified: test signing key, client factory, signed-in user fixtures, upload helper |
| `tests/test_auth.py`, `test_resources.py`, `test_image_api.py` | **New** (60 tests) |
| `tests/test_api.py`, `test_config.py` | Updated for Step 3 |

### Frontend (`frontend/`)

| File | Change |
| --- | --- |
| `src/lib/api/client.ts` | Rewritten: credentials, CSRF header, shared one-time refresh on `401`, CSRF reload, `apiBlob`, `apiUpload` (progress) |
| `src/lib/api/config.ts`, `schemas.ts`, `use-backend-status.ts` | Updated: same-host default, resource schemas |
| `src/lib/api/endpoints.ts`, `use-api.ts` | **New:** typed endpoint wrappers, data hook |
| `src/features/auth/session-provider.tsx` | **New:** session restore, sign-in/up/out, expiry handling, safe redirect paths |
| `src/features/auth/login-form.tsx`, `register-form.tsx`, `schemas.ts` | Connected to the API; password policy mirrored; visibility toggle |
| `src/components/ui/password-input.tsx`, `confirm-dialog.tsx` | **New** |
| `src/components/layout/app-shell.tsx` | Route guard, user name, sign-out; preview card wording corrected |
| `src/features/inspections/components/new-inspection-form.tsx` | Real save workflow (create → upload with progress → ready), retry-safe |
| `src/features/inspections/components/image-preview-grid.tsx` | Per-photo upload status |
| `src/features/inspections/components/dashboard-overview.tsx`, `inspections-list.tsx`, `inspection-detail.tsx`, `private-image.tsx` | **New** |
| `src/features/inspections/messages.ts`, `use-private-image.ts`, `use-private-images.ts` | **New** |
| `src/features/inspections/schema.ts`, `constants.ts`, `local-images.ts` | Notes, saved vehicle, nickname; comments |
| `src/features/settings/settings-content.tsx` | **New:** real account settings |
| `src/app/layout.tsx` | `SessionProvider` |
| `src/app/(app)/dashboard`, `inspections`, `inspections/new`, `inspections/[id]`, `settings` pages; `src/app/(auth)/login/page.tsx` | Use the new components (same layout) |
| `src/lib/utils.ts` | `newClientId()` (UUID fallback outside secure contexts) |
| `e2e/start-backend.mjs`, `helpers.ts`, `inspection-flow.spec.ts`, `security.spec.ts`, `playwright.config.ts` | **New:** E2E suite |
| `package.json`, `package-lock.json` | `@playwright/test` 1.66.1 (dev), `test:e2e` script |
| `next.config.ts`, `tsconfig.json`, `eslint.config.mjs`, `.prettierignore`, `.gitignore` | Separate E2E build directory and its ignores |
| `.env.example`, `README.md` | Updated |

### Repository documentation

`README.md`, `docs/API_CONTRACTS.md`, `docs/SYSTEM_ARCHITECTURE.md` (§14 updated, §16 new),
this report. `docs/DATABASE_DESIGN.md` is unchanged (no schema change). The research document
and datasets were not touched.

## 3. Authentication architecture

```
Browser ── credentials + X-Requested-With (+ X-CSRF-Token on unsafe requests) ──► FastAPI
  cookies (HttpOnly):
    autoinspect_access   Path=/api           15 min    SameSite=Lax     signed: session_id.expiry.HMAC
    autoinspect_refresh  Path=/api/v1/auth   ≤ 7 days  SameSite=Strict  random; only SHA-256 stored
```

- **One `auth_sessions` row per sign-in** (`refresh_token_hash`, `expires_at`, `revoked_at`,
  `last_used_at`, `user_agent`, `ip_address`). The access token only names the session; every
  authenticated request loads the row and the user, so logout, revocation and disabled accounts
  take effect immediately.
- **Refresh rotation:** `POST /auth/refresh` revokes the current row and creates a new one with
  the same absolute expiry; the session cannot be extended beyond 7 days without signing in.
- **Reuse detection:** presenting an already-rotated refresh token more than 30 seconds after
  rotation revokes every session of that user (likely theft). Within 30 seconds (two tabs
  refreshing at once) it is a plain `401`.
- **Signing key:** `AUTOINSPECT_SECRET_KEY` (≥ 32 characters) is required in production; in
  development a random key is generated once into the git-ignored key file, on first use.
- **Frontend:** `SessionProvider` restores the session with `GET /auth/me` (one silent refresh
  if needed), keeps the CSRF token in memory only, and sends the user back to
  `/login?reason=expired` when the session can no longer be refreshed. No token is ever stored in
  `localStorage` or `sessionStorage`, and JavaScript never sees the session cookies.

## 4. Security mechanisms implemented

| Threat | Mechanism | Verified by |
| --- | --- | --- |
| Password theft from the DB | Argon2id (64 MiB, t = 3, p = 4), rehash on login | `test_register_creates_user_with_argon2id_hash_and_session` |
| Weak passwords | Policy: 10–128 chars, letter + digit/symbol, not one repeated char, not common, not containing the email | parametrised `test_weak_passwords_rejected`, E2E policy test |
| Account enumeration | Same `401` for unknown email and wrong password; dummy hash keeps timing similar | `test_invalid_credentials_are_generic`, E2E invalid login |
| Brute force | 5 failures/email and 20/IP per 15 min; 10 registrations/IP/hour → `429` + `Retry-After` | `test_login_rate_limited_after_repeated_failures` |
| Privilege escalation | Role is never accepted from clients (`extra = forbid`); admins have no data bypass | `test_register_validation_and_no_role_escalation`, `test_admin_role_grants_no_access_to_other_users_data` |
| Session theft / replay | HttpOnly cookies, short access lifetime, rotation, reuse detection, server-side revocation | `test_reused_refresh_token_revokes_all_sessions`, `test_expired_access_token_then_refresh`, `test_logout_revokes_server_side_session` |
| CSRF | SameSite cookies; Origin and `Sec-Fetch-Site` check on unsafe `/api` requests; session-bound `X-CSRF-Token` on authenticated unsafe routes; `X-Requested-With` on sign-in routes (forces preflight) | `test_state_changing_requests_require_csrf_token`, `test_csrf_token_of_another_session_is_rejected`, `test_cross_site_requests_rejected`, `test_login_requires_client_header` |
| IDOR | Owner filter in every repository query; `404` for others' resources | `test_users_cannot_access_each_others_resources`, E2E two-user test |
| Malicious uploads | Content-based format detection, pixel limit before decode, full decode, re-encode, size/dimension limits, early `413` | `test_invalid_uploads_rejected`, `test_oversized_upload_rejected` |
| Location leaks in photos | EXIF/GPS/XMP/ICC removed; orientation applied | `test_exif_and_gps_removed_on_upload` |
| Public file exposure | No static route; owner-checked endpoint; `Cache-Control: private`; no paths in responses | `test_upload_list_get_and_content`, `test_api` (`/uploads/...` → 404) |
| Information leaks in errors | RFC 9457 bodies; validation errors do not echo input; 5xx details logged only | `test_upload_storage_failure_leaves_nothing` (checks `disk full` is not returned) |
| CORS misuse | Explicit allow-list, no wildcards, credentials only for listed origins; CORS is not treated as auth | `test_cors_preflight_allows_auth_headers_for_frontend_only` |

## 5. Vehicle API

`POST/GET /api/v1/vehicles`, `GET/PATCH/DELETE /api/v1/vehicles/{id}`. Fields: make, model,
year (1886–2100), body type, nickname; all optional. VIN, plate and identity-document fields do
not exist and are rejected (`422`). An optional client-generated `id` makes creation idempotent
(`201` first time, `200` on retry, `409 ID_CONFLICT` if another user owns that id). Deleting a
vehicle keeps its inspections (`vehicle_id` set to `null` by `ON DELETE SET NULL`); tested by
`test_deleting_vehicle_keeps_inspections`. Contract: `API_CONTRACTS.md` §4.2.

## 6. Inspection API

`POST/GET /api/v1/inspections`, `GET /inspections/stats`, `GET/PATCH/DELETE /inspections/{id}`,
`POST /inspections/{id}/analysis` (always `503`).

- **Creation:** optional `title` (default "Untitled inspection"), `notes`, and either a saved
  `vehicle_id` (must be the user's) or an inline `vehicle` that is created in the same
  transaction. Always created as `draft`. Optional client `id` makes retries return the existing
  inspection without duplicating it or its inline vehicle.
- **Lifecycle:** clients may switch only between `draft` and `ready`; `ready` requires at least
  one photo; photos can be changed only in `draft`. Analysis states are never settable and are
  never shown as reached.
- **Listing:** pagination (`page`, `page_size` ≤ 100), case-insensitive search across title,
  notes and vehicle make/model/nickname (LIKE wildcards escaped), status filter, sort by newest,
  oldest or recently updated; each item includes the photo count and a cover thumbnail URL.
- **Stats:** total, draft, ready, archived, photos and vehicles: real counts only.
- **Deletion:** deletes the inspection and its dependent rows, commits, then removes the files.
  The response reports `removed_files` and `pending_cleanup_files`.
- **Persistence:** `test_data_persists_across_backend_restart` creates data with one app
  instance and reads it (including the photo bytes and the session) with a new instance on the
  same database and storage; the E2E suite also checks a full page reload.

## 7. Image upload and private access

- **Upload:** `POST /inspections/{id}/images` (multipart: `file`, optional `declared_view`). The
  route checks ownership, draft status and the 20-photo limit, reads the body in 1 MiB chunks up
  to the limit, then runs the Step 2 ingest pipeline: content-based JPEG/PNG/WebP detection
  (animations rejected), decompression-bomb pixel limit before decoding, full decode, EXIF
  orientation, metadata removal, dimension limits (shorter side ≥ 256 px), canonical
  re-encoding, SHA-256, thumbnail (≤ 480 px), opaque storage key. Duplicate photos in the same
  inspection → `409 IMAGE_DUPLICATE`. If storage fails part-way, already-written files are
  removed and no row is created (`test_upload_storage_failure_leaves_nothing`).
- **Delivery:** `GET …/images/{image_id}/content[?variant=thumbnail]`, only for the owner, with
  `Cache-Control: private, max-age=300`, `ETag`/`If-None-Match` (`304`), `Vary: Cookie`,
  `X-Content-Type-Options: nosniff`, `Content-Disposition: inline`. No static mount and no
  filesystem paths anywhere in the API. The frontend fetches photos with credentials and shows
  them through short-lived object URLs that are revoked on unmount.
- **Deletion and recovery:** files are removed only after the database commit. A locked file is
  reported in `pending_cleanup_files`; it is unreferenced and never served.
  `python -m app.cli storage orphans [--delete] [--min-age SECONDS]` lists or removes such files.
  It only considers keys in the application's own format, not referenced by any row and older
  than one hour (so in-flight uploads and unrelated files are never touched). Tested by
  `test_delete_with_locked_file_reports_pending_cleanup` and
  `test_orphan_scan_ignores_unrelated_files`.
- **Upload UI:** drag-and-drop and multi-select, previews, removal before saving, client-side
  checks (type, 15 MB, decodable, ≥ 256 px, duplicates, 20-photo limit), per-photo progress
  bars, per-photo errors, and "Retry failed uploads".

## 8. Frontend integration

The approved visual design was kept: existing cards, notices, empty states, badges, the
dropzone and the results viewer are reused, and only honest wording that had become false
(e.g. "Sign-in is not available yet") was replaced.

| Page | Behaviour |
| --- | --- |
| `/login` | Real sign-in, field validation, generic server error, throttling message, loading state, password visibility toggle, "session ended" notice, return to the requested page (only same-site paths are accepted) |
| `/register` | Real registration, client mirror of the password policy (the server stays authoritative), email-taken and weak-password errors on the right field, loading state, toggle |
| Shell | Protected routes (loading skeleton, redirect to sign-in, "backend not reachable" with retry), user name and sign-out; pages are remounted per user so no other user's data stays in memory |
| `/dashboard` | Real counts (inspections, drafts, ready, photos), five recent inspections with thumbnails, pipeline and backend status. No invented numbers |
| `/inspections/new` | Title, notes, saved vehicle or new vehicle details, photos. Save = create (client UUID) → upload each photo with progress → mark ready → open the detail page. On partial failure the inspection stays a draft, successful photos are kept, and retrying never creates a duplicate inspection |
| `/inspections` | Search (debounced), status filter, sort, pagination (state kept in the URL), view, delete with confirmation, empty and no-results states |
| `/inspections/[id]` | Saved notice with the required analysis message, editable details, status (mark ready / back to draft), "Request analysis" (shows the `503` message), photo list with delete (draft only), add more photos, results viewer with the private photos and no analysis, delete with confirmation, "not found" for unknown or foreign ids |
| `/settings` | Real profile name, read-only email, password change (signs out other sessions), sign out everywhere, saved vehicles (delete keeps inspections), account deletion with password confirmation. No decorative controls |

## 9. Database and migration changes

**None.** Step 3 uses the existing tables of revision `0001` (`users`, `auth_sessions`,
`vehicles`, `inspections`, `inspection_images`; the analysis-related tables are untouched).
`python -m app.cli db check` reports *"No new upgrade operations detected."* The real database
`backend/data/autoinspect.db` was not reset, migrated, deleted or written by any test.

## 10. Automated test results (executed 2026-12-21)

### Backend (`backend/`)

| Command | Result |
| --- | --- |
| `python -m pytest` | **190 passed, 1 skipped**, 1 warning (Starlette/httpx deprecation notice), 25 s. Skip: `test_storage.py:84`, symlinks not permitted for this Windows account |
| `ruff check .` | All checks passed |
| `ruff format --check .` | 68 files already formatted |
| `python -m mypy` (strict) | Success: no issues found in 67 source files |
| `python -m app.cli db check` | No new upgrade operations detected |

Tests per file: `test_auth` 30 (new), `test_resources` 15 (new), `test_image_api` 15 (new),
`test_api` 14, `test_config` 14, `test_contracts` 22, `test_db_integrity` 15,
`test_image_ingest` 12, `test_image_processing` 27, `test_migrations` 7, `test_storage` 20.

Coverage of the required scenarios:

- **Auth:** registration, duplicate email (case-insensitive), weak passwords, validation, login,
  `/me`, logout with server-side revocation, generic invalid credentials, inactive account, rate
  limit, expired access token with refresh, absolute expiry, refresh keeps expiry, reuse
  detection, missing/wrong/foreign CSRF token, cross-site and foreign-origin requests, client
  header requirement, CORS preflight, profile, password change, sign out everywhere.
- **Authorization:** user A cannot read, list, modify, upload to, analyse or delete user B's
  vehicles, inspections, photos or photo bytes (all `404`); anonymous access `401`; admin has no
  bypass.
- **Vehicles and inspections:** CRUD, idempotent ids, vehicle deletion keeps inspections,
  lifecycle rules, pagination, search (including literal `%`), filter, sort, stats, empty list,
  persistence after restart, analysis `503` creates nothing, account deletion purges rows and
  files.
- **Images:** valid upload, path-traversal filename sanitised, invalid formats (empty, PDF,
  GIF, truncated, too small), oversized, duplicate, limit, draft lock, protected download with
  cache headers and `304`, thumbnail, EXIF/GPS removal and orientation, safe deletion, storage
  failure during upload, locked file on delete → pending cleanup → orphan recovery, unrelated
  files ignored.

All backend tests use temporary SQLite files, temporary storage and in-memory synthetic images.

### Frontend (`frontend/`)

| Command | Result |
| --- | --- |
| `npm run typecheck` (`next typegen` + `tsc --noEmit`) | Passed |
| `npm run lint` (ESLint 10, Next + TypeScript + React Compiler rules) | Passed, 0 problems |
| `npm run format:check` | All matched files use Prettier code style |
| `npm run build` | Compiled successfully; 14 routes generated |

## 11. Browser end-to-end results

`npm run test:e2e` (Playwright 1.66.1, installed Microsoft Edge, headless). The configuration
starts an isolated backend on port 8100 (database, uploads and signing key in
`<OS temp>/autoinspect-e2e`, wiped at each start) and a production build on port 3100, so the
developer's own servers and `backend/data` are untouched. Photos are synthetic canvas images.

**Final run: 8 passed (49.7 s).**

| Test | Steps verified |
| --- | --- |
| Full inspection lifecycle | register → empty dashboard → create inspection with new vehicle and 2 photos → detail page with required message, vehicle, photo count, private images, Ready status → "Request analysis" shows the 503 message → reload persistence → second inspection reusing the saved vehicle → history, search, no-results, status filter → dashboard counts → delete with confirmation → logout → protected redirect → login returns to the requested page → delete the last inspection |
| Anonymous visitor | `/dashboard` redirects to `/login?next=%2Fdashboard` |
| Invalid login | generic error for a wrong password **and** for an unknown email; stays on `/login` |
| Password policy and toggle | short password blocked in the browser; visibility toggle switches the input type |
| Invalid upload | fake JPEG and text file rejected with reasons; saving without photos blocked |
| Expired session | cookies removed → next navigation lands on `/login?...&reason=expired` with notice |
| Backend unavailable | API requests blocked → "The backend is not reachable" → retry recovers |
| Two-user isolation | Bob's history is empty, Alice's inspection URL shows "Inspection not found", and the API returns `404` for Bob |

## 12. Problems encountered and fixes

| Problem | Fix |
| --- | --- |
| Importing the app would have written a signing-key file into the real `backend/data` | The key is loaded lazily on first use; tests use an explicit key and a temporary key file |
| Upload route was `async` but did blocking image work | Made it a sync route (runs in the thread pool), reading the body in chunks with a hard limit |
| A storage failure's internal message (`disk full`) reached the client | Error handler now returns only the generic title for 5xx errors (except `503`); details stay in the log |
| New API tests used 320×240 images, below the 256 px minimum | Tests use 400×300 synthetic images |
| Photo-limit test produced identical images (duplicate hashes) | Distinct colours per image |
| React Compiler lint rules: non-literal `useCallback` deps, `watch()`, ref read during render | Loader kept in a ref keyed by deps; `useWatch`; inspection id held in state |
| Sign-out raced with the route guard (`/login?next=…` instead of `/login`) | Guard distinguishes a deliberate sign-out from an expired session (found by E2E) |
| `crypto.randomUUID` is missing outside secure contexts (e.g. LAN IP over http) | `newClientId()` falls back to `crypto.getRandomValues` |
| Playwright strict-mode collisions (icon link names, Next's route announcer `role="alert"`) | Exact names and filtered locators |
| On Windows Playwright kills the server process tree, so exit-time cleanup never ran; 4 temporary test folders (test DB + synthetic images from these runs) were left | Fixed folder in the OS temp directory, wiped at start; the 4 leftovers were deleted |
| ESLint/Prettier scanned the E2E build output; `next build` added `.next-e2e` types to `tsconfig.json` | Ignore lists updated; `tsconfig.json` kept consistent with what Next maintains |

## 13. Remaining limitations

- **Git is not installed** (`git` is not on PATH and no Git for Windows installation exists), so
  the repository was not initialised and nothing was committed. Installing Git needs a download
  and your approval. The existing `.gitignore` files already exclude `.env`, `backend/data/`
  (database, photos, backups, signing key), build output and test artefacts.
- **OneDrive:** by default the database, photos, backups and development signing key are inside
  this OneDrive-synced folder. Use the absolute-path settings (README "Privacy and OneDrive")
  before storing real photos. Existing runtime data is never moved automatically.
- **Throttling is in-memory and per process:** limits reset when the API restarts and would need
  a shared store with several workers.
- No email verification or password reset (needs an email provider decision).
- The `archived` status exists in the schema but has no UI or API transition yet.
- The report page (`/inspections/[id]/report`) is still the Step 1 outline; reports belong to a
  later phase.
- Orphaned files are removed by the CLI command, not automatically.
- Production deployment needs HTTPS (cookies are `Secure` there) and a configured secret key;
  frontend and API must be served on the same site.
- E2E tests run on Edge (Chromium) only; there are no frontend unit tests yet.
- No AI inference, severity calibration or cost model exists; analysis is reported unavailable.

## 14. Start commands

```powershell
# Backend (terminal 1)
cd backend
.\.venv\Scripts\python -m pip install -e ".[dev]"     # installs argon2-cffi and python-multipart
.\.venv\Scripts\python -m app.cli db upgrade
.\.venv\Scripts\python -m app.cli serve --reload       # http://localhost:8000/docs

# Frontend (terminal 2)
cd frontend
npm install
npm run dev                                            # http://localhost:3000/register

# Checks
cd backend;  .\.venv\Scripts\python -m pytest; .\.venv\Scripts\ruff check .; .\.venv\Scripts\ruff format --check .; .\.venv\Scripts\python -m mypy; .\.venv\Scripts\python -m app.cli db check
cd frontend; npm run check; npm run build; npm run test:e2e

# Maintenance: list / remove stored files no inspection references
cd backend; .\.venv\Scripts\python -m app.cli storage orphans [--delete]
```

## 15. Readiness for Step 4

Ready:

- Inspections, photos and their canonical stored images exist with stable ids, owner scoping and
  SHA-256 hashes: the inputs an inference worker needs.
- The analysis entry point (`POST /inspections/{id}/analysis`) and its ownership check exist;
  it can create an `inference_runs` row once a validated model version is registered, instead of
  returning `503`.
- AI result contracts (`backend/app/schemas/ai.py`), the `model_versions` registry and the
  pipeline status endpoint are in place; the UI already shows per-stage availability and an
  unanalysed results viewer.
- The lifecycle rule that clients cannot set analysis states is enforced, so a worker can own the
  `queued → processing → completed/partially_completed/failed` transitions.

Before or during Step 4:

- Decide the inference worker process model on SQLite (single worker, atomic claim; see
  `DATABASE_DESIGN.md` §6.1).
- Register real model versions only from generated evaluation reports; keep severity and cost
  unavailable until calibrated/trained.
- Install Git and make the first local commit (pending your approval).
