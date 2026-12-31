# AutoInspect AI — Database Design (Proposed)

> **Document status:** Logical design (§1–§5, written in Step 0) **plus implementation notes (§6, Step 2).**
> **Step 2 update:** All 14 tables are implemented as SQLAlchemy models (`backend/app/models/`) and created by the Alembic migration `0001` (`backend/migrations/versions/`). For local development the database is **SQLite** (`backend/data/autoinspect.db`). This is a local-development adaptation that overrides the PostgreSQL choice in §1. §6 lists every deviation and the PostgreSQL migration path. The AI result tables are **empty**: no predictions are seeded or simulated.
> Tags: **[R]** research report, **[E]** engineering recommendation, **[X]** open decision.

## 1. Design Principles [E]

- PostgreSQL. Primary keys are `uuid`. Timestamps are `timestamptz` (UTC). Most tables have `created_at` and `updated_at`.
- Results are **append-only per inference run**. A re-run creates new rows, and old results remain for traceability.
- Model outputs store **class labels as strings plus the class index**, together with the model version that defines the class map. Integer indexes are never interpreted without the class map.
- Every "maybe absent" output has an explicit **status enum**, so the application never has to guess what a `NULL` means.
- Masks are stored as COCO **RLE** in `jsonb`. These are compact, usually a few KB per instance. Very large payloads can spill to object storage through a `mask_uri`.
- Do not normalize further than the queries need. Do not add tables for features that are not planned.
- The **training datasets, including the repair-cost dataset, are not stored in this application database.** They live in `ml/`, versioned by manifest. The app DB stores only references to them (dataset IDs and hashes) inside the model-version metadata.

## 2. Entity-Relationship Overview

```
users 1─* auth_sessions
users 1─* vehicles
users 1─* inspections *─0..1 vehicles
inspections 1─* inspection_images
inspections 1─* inference_runs *─1 model_versions (part, damage, severity-config, cost: 4 FKs, nullable where stage unavailable)
inference_runs 1─* image_analyses *─1 inspection_images
image_analyses 1─* part_segments
image_analyses 1─* damage_detections
damage_detections 1─1 damage_part_associations *─0..1 part_segments
damage_part_associations 1─0..1 severity_assessments
severity_assessments 1─0..1 repair_cost_estimates
inspections 1─* inspection_reports *─1 inference_runs
```

## 3. Entities

### 3.1 `users`

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| email | citext UNIQUE | |
| password_hash | text | Argon2id |
| full_name | text | |
| role | enum `user`, `admin` | |
| is_active | bool | |
| last_login_at | timestamptz null | |
| created_at, updated_at | timestamptz | |

### 3.2 `auth_sessions` (supports auth; not in the brief's list) [E]

| Column | Type | Notes |
|---|---|---|
| id, user_id → users | uuid | |
| refresh_token_hash | text UNIQUE | Hashed, never stored in plaintext |
| expires_at, revoked_at, created_at | timestamptz | |
| user_agent | text null | |

### 3.3 `vehicles`

| Column | Type | Notes |
|---|---|---|
| id, owner_user_id → users | uuid | |
| make, model | text null | Optional vehicle context. Whether it is used as a cost feature is **[X] (U12)** |
| year | smallint null | |
| body_type | text null | |
| nickname | text null | Shown in the UI |
| created_at, updated_at | | |

Licence plates and VINs are **not collected** (privacy-preserving default) **[E]**.

### 3.4 `inspections`

| Column | Type | Notes |
|---|---|---|
| id, owner_user_id → users | uuid | |
| vehicle_id → vehicles | uuid null | |
| title | text | |
| notes | text null | |
| status | enum `draft`, `ready`, `archived` | Analysis status comes from the latest `inference_runs` row |
| created_at, updated_at, submitted_at | | |

Index: `(owner_user_id, created_at desc)`.

### 3.5 `inspection_images`

| Column | Type | Notes |
|---|---|---|
| id, inspection_id → inspections (cascade) | uuid | |
| storage_key | text | Opaque key of the canonical, EXIF-stripped image |
| thumbnail_key | text null | |
| original_filename | text | Sanitized; display only |
| content_type | text | |
| width, height | int | Canonical image dimensions. Masks use the same coordinate frame |
| size_bytes | bigint | |
| sha256 | char(64) | Hash of the canonical image (traceability) |
| declared_view | enum null (`front`, `rear`, `left`, `right`, `front_left`, …) | Optional user hint. Not used by models unless decided **[X]** |
| status | enum `uploaded`, `validated`, `rejected` | |
| rejection_reason | text null | |
| uploaded_at | | |

Constraint: `UNIQUE(inspection_id, sha256)` prevents duplicate uploads within an inspection.

### 3.6 `model_versions` (the model and config registry)

This table covers trained models **and** versioned non-learned configurations, such as severity thresholds and association parameters, so that every result can be traced the same way.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| task | enum `part_segmentation`, `damage_segmentation`, `association_config`, `severity_config`, `cost_regression` | |
| name, version | text | `UNIQUE(task, name, version)` |
| framework | text null | For example the library name and version. Null for configs |
| artifact_uri | text null | Weights file in object storage |
| artifact_sha256 | char(64) null | Verified at load time |
| class_map | jsonb null | `{index: label}` exactly as used in training |
| preprocessing | jsonb null | Input size, normalization, etc., exported from training |
| config | jsonb null | For example association parameters or severity thresholds. **Empty until calibrated [X]** |
| training_data_ref | jsonb | Dataset name, version, split-manifest hash |
| training_run_ref | text | Experiment-tracker run ID and code commit |
| eval_report_uri | text | Generated evaluation report |
| metrics | jsonb | **Copied programmatically** from the eval report. Never hand-entered |
| status | enum `registered`, `active`, `retired` | At most one `active` per task (partial unique index) |
| created_at, activated_at, retired_at | | |

### 3.7 `inference_runs`

| Column | Type | Notes |
|---|---|---|
| id, inspection_id → inspections | uuid | |
| triggered_by → users | uuid | |
| status | enum `queued`, `processing`, `completed`, `partially_completed`, `failed` | Doubles as the job queue (claimed with `SKIP LOCKED`) |
| part_model_version_id → model_versions | uuid null | |
| damage_model_version_id → model_versions | uuid null | |
| association_config_version_id → model_versions | uuid null | |
| severity_config_version_id → model_versions | uuid null | Null means severity is uncalibrated or unavailable |
| cost_model_version_id → model_versions | uuid null | Null means no cost model |
| pipeline_code_version | text | Git commit or package version of `inference/` |
| runtime_env | jsonb | Python, torch and CUDA versions, device |
| run_config | jsonb | Score thresholds etc. actually used |
| attempt | smallint | |
| claimed_at, heartbeat_at, started_at, finished_at | timestamptz null | |
| error_code, error_detail | text null | Sanitized |
| created_at | | |

Index: `(status, created_at)` for job claiming, and `(inspection_id, created_at desc)`.

### 3.8 `image_analyses` (one image's processing within a run) [E]

| Column | Type | Notes |
|---|---|---|
| id, inference_run_id → inference_runs, image_id → inspection_images | uuid | `UNIQUE(inference_run_id, image_id)` |
| status | enum `pending`, `processed`, `failed` | |
| error_code, error_detail | text null | |
| timings_ms | jsonb | Per stage |
| image_sha256 | char(64) | Hash at analysis time (guards against the image changing later) |

### 3.9 `part_segments` (Stage 1 output)

| Column | Type | Notes |
|---|---|---|
| id, image_analysis_id → image_analyses | uuid | |
| class_index | int | |
| class_label | text | Resolved through the run's part-model class map |
| confidence | real | |
| mask_rle | jsonb | COCO RLE `{size:[h,w], counts}` at canonical image resolution |
| bbox | int[4] | `[x, y, w, h]` in pixels |
| area_px | int | Computed from the mask |

### 3.10 `damage_detections` (Stage 2 output)

The same columns as `part_segments`, plus nothing else. The labels resolve through the damage-model class map. These are kept as a separate table for clarity and independent indexing.

### 3.11 `damage_part_associations` (Stage 3)

| Column | Type | Notes |
|---|---|---|
| id | uuid | |
| damage_detection_id → damage_detections | uuid UNIQUE | One association record per damage |
| part_segment_id → part_segments | uuid null | Null unless `status = assigned` |
| status | enum `assigned`, `ambiguous`, `unassigned` | **[R]** never forces an assignment |
| intersection_px | int null | `|D ∩ P|` for the chosen part |
| damage_coverage | numeric null | `|D ∩ P| / |D|` (share of the damage inside the part) |
| candidates | jsonb | All parts with non-zero overlap: `[{part_segment_id, label, intersection_px, damage_coverage}]`, to support multi-part analysis (U7) |
| reason | text null | For example `below_min_overlap` or `margin_too_small` |

### 3.12 `severity_assessments` (Stage 4)

| Column | Type | Notes |
|---|---|---|
| id | uuid | |
| association_id → damage_part_associations | uuid UNIQUE | Only created when an association record exists |
| damage_ratio | numeric null | `|D ∩ P| / |P|` **[R]**. Null when not assigned |
| severity | enum `minor`, `moderate`, `severe` null | **Null until thresholds are calibrated** |
| status | enum `assessed`, `uncalibrated`, `not_assessable` | |
| reason | text null | |

The thresholds themselves live in `model_versions.config` for `severity_config`, and are referenced from the run.

### 3.13 `repair_cost_estimates` (Stage 5)

| Column | Type | Notes |
|---|---|---|
| id | uuid | |
| severity_assessment_id → severity_assessments | uuid UNIQUE | |
| status | enum `estimated`, `model_unavailable`, `not_estimable` | |
| features | jsonb | The **exact** feature vector given to the model (audit and reproducibility) |
| currency | char(3) null | ISO 4217. The market and currency are **[X] (U12)** |
| point_estimate | numeric(12,2) null | |
| interval_low, interval_high | numeric(12,2) null | Only if a validated uncertainty method exists **[X] (U14)** |
| reason | text null | For example `association_unassigned` or `category_not_in_training_vocabulary` |

### 3.14 `inspection_reports`

| Column | Type | Notes |
|---|---|---|
| id, inspection_id → inspections, inference_run_id → inference_runs | uuid | |
| version | int | `UNIQUE(inspection_id, version)` |
| template_version | text | |
| snapshot | jsonb | An immutable, denormalized copy of everything rendered (findings, statuses, model versions, disclaimers) |
| pdf_storage_key | text null | Unused: the PDF is drawn from the snapshot at download time |
| generated_by → users, generated_at | | |

## 4. Integrity Rules [E]

- **Cascades:** deleting an inspection cascades to its images, runs, analyses, results and reports. Storage objects are cleaned up by a tracked job.
- A `CHECK` constraint keeps `damage_part_associations.part_segment_id` and `status = 'assigned'` consistent.
- A `CHECK` requires `severity IS NOT NULL` exactly when `status = 'assessed'`.
- A `CHECK` requires `point_estimate IS NOT NULL` exactly when `status = 'estimated'`.
- Partial unique index: `model_versions(task) WHERE status = 'active'`.
- Application-level rule: a part segment and a damage detection linked by an association must belong to the **same** `image_analysis`. This is enforced in the service layer and tested.

## 5. Intentionally Excluded (for now) [E]

- Cross-image damage fusion tables. These wait on U17.
- Audit-log, notification and organization/multi-tenant tables.
- Storage of training or cost datasets.
- A separate repair-action table. Repair action appears as a feature inside `features` until U13 is resolved.

## 6. Implementation Notes: SQLite Local-Development Adaptation (Step 2) [E]

**Decision.** For Step 2 the project must run on one Windows machine with no external infrastructure. The application database is therefore **SQLite** (`AUTOINSPECT_DATABASE_URL=sqlite:///./data/autoinspect.db`, resolved relative to `backend/`). This overrides the PostgreSQL recommendation in §1 for local development only. The schema stays portable so it can move to PostgreSQL later (§6.4).

### 6.1 Portable replacements for PostgreSQL-specific features

| §1–§4 design (PostgreSQL) | Implemented (portable) | On SQLite | On PostgreSQL later |
| --- | --- | --- | --- |
| `uuid` PK | `sa.Uuid` | `CHAR(32)` hex | native `uuid` |
| `timestamptz` | `UTCDateTime` type decorator | naive UTC text; tz re-attached on load; naive input rejected | `timestamptz` |
| `jsonb` | `JSON().with_variant(JSONB, "postgresql")` | JSON text (no GIN indexes) | `jsonb` |
| `citext` email | `email = lower(email)` CHECK + UNIQUE; the service lower-cases input | enforced by CHECK | same (or switch to `citext`) |
| enum types | `VARCHAR` + named CHECK constraint (`native_enum=False`) | enforced | same, so no `CREATE TYPE` migrations are needed |
| `numeric(12,2)` money | `MoneyDecimal` type decorator | canonical decimal **text** (exact, never float) | `numeric(12,2)` |
| `int[4]` bbox | JSON array `[x, y, w, h]` | JSON | `jsonb` |
| Partial unique index (one `active` per task) | `Index(..., unique=True, sqlite_where=…, postgresql_where=…)` | **real** partial index (SQLite supports them) | same |
| CHECK constraints (§4) | named CHECK constraints | enforced | same |
| `SELECT … FOR UPDATE SKIP LOCKED` job claiming | **Not available on SQLite.** No worker exists in Step 2 | Plan: a single worker claims a run with an atomic `UPDATE … WHERE status='queued'` inside `BEGIN IMMEDIATE`. This is safe for one worker process | `SKIP LOCKED` for multiple workers |
| Transactional DDL | SQLAlchemy emits `BEGIN` itself (pysqlite autocommit disabled) | migrations are atomic | native |

SQLite connection settings: `PRAGMA foreign_keys=ON` (SQLite does not enforce FKs by default), `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`. Requests that change data start with `BEGIN IMMEDIATE`, so that they wait for the analysis worker and do not fail. Alembic runs in batch mode on SQLite. Foreign-key enforcement is suspended during a migration, because table rebuilds would otherwise fire `ON DELETE CASCADE`. `PRAGMA foreign_key_check` must pass before the migration completes.

### 6.2 Deviations from §3 column lists

| Table | Change | Reason |
| --- | --- | --- |
| `inference_runs` | `triggered_by` → `triggered_by_user_id`, nullable, `ON DELETE SET NULL` | Keeps run history if a triggering admin account is removed |
| `inspection_reports` | `generated_by` → `generated_by_user_id`, nullable, `SET NULL` | Same reason |
| `model_versions` | `training_data_ref`, `training_run_ref`, `eval_report_uri`, `metrics` are nullable at DB level | `association_config`/`severity_config` rows may not have a training run. The registry service (Phase 7) enforces the "eval report required" rule per task |
| `model_versions` | CHECK: `active` ⇒ `activated_at` set and `retired_at` null | Traceability |
| `inference_runs` model FKs | `ON DELETE RESTRICT` | A version used by a run can be retired, never deleted |
| `inspection_images` | `status` defaults to `validated` (only sanitised images are stored). CHECK: `rejection_reason` present ⇔ `rejected`. `thumbnail_key` UNIQUE | Explicit states |
| `image_analyses` | CHECK: `failed` ⇒ `error_code` present | Explicit failures |
| `severity_assessments` | CHECK: `damage_ratio` required unless `not_assessable`. Ratio in [0, 1] | Matches `AI_INTEGRATION_PLAN.md` §7 |
| `repair_cost_estimates` | CHECKs: currency with any amount; interval both-or-neither and only when `estimated` | No amount without a trained model |
| `part_segments`, `damage_detections` | CHECKs: `confidence ∈ [0,1]`, `area_px ≥ 0`, `class_index ≥ 0` | Data validity |

All cascades of §4 are implemented with `ON DELETE CASCADE`. The service-level rule "association links a part and a damage of the same `image_analysis`" is also enforced in the Pydantic contract `ImageAnalysisResult` (`backend/app/schemas/ai.py`).

### 6.3 Storage files vs. rows

Images are files under `backend/data/uploads/` (opaque keys), never BLOBs. `inspection_images` stores the key, thumbnail key, sanitised display filename, content type, canonical width and height, byte size and SHA-256. Files are written before the row. A failed insert removes them again, and a delete purges files only after the row deletion is committed (`backend/app/services/image_ingest.py`).

### 6.4 Future PostgreSQL migration strategy

1. Add a driver (`psycopg[binary]`) and set `AUTOINSPECT_DATABASE_URL=postgresql+psycopg://…`.
2. Run `alembic upgrade head` on an **empty** PostgreSQL database. The same migration produces native `uuid`, `timestamptz`, `jsonb` and `numeric` columns, CHECKs and the partial unique index.
3. Copy data table by table in FK order (users → … → inspection_reports) with a one-off script. Re-validate with `alembic check` and row counts. Copy `data/uploads/` to the target storage backend (an S3-compatible `StorageBackend`).
4. Optional follow-up migrations: GIN indexes on `jsonb`, a `citext` email column, and the `SKIP LOCKED` worker claim.
5. Keep SQLite for tests only if behaviour stays identical. Otherwise run the test suite against PostgreSQL in CI.
