# AutoInspect AI — Development Roadmap (Proposed)

> **Document status:** PROPOSED plan. No phase has started.
> Tags: **[R]** research report, **[E]** engineering recommendation, **[X]** open decision.

## Overview and Critical Path [E]

```
Track A (application)   P1 Frontend ─► P2 Backend/DB ─► P3 Auth & Inspections ─► P4 Results UI & Reports ─┐
                                                                                                          ├─► P7 AI Integration ─► P8 E2E & Deploy
Track B (research)      P5 Dataset Audit & Prep ─────────────► P6 Training & Evaluation ──────────────────┘
                        P5b Cost-data collection (long lead time) ─► P6 cost model
                        P5c Severity reference set ─────────────► P6 threshold calibration
```

- **Track B is the critical path.** Phase 5 should start **in parallel with Phase 1**, not after Phase 4.
- **Cost-data collection (U12)** and the **severity reference set (U10)** depend on people (workshops, reviewers) and have the longest lead time. Start them early.
- Track A can be fully built and tested without any model. Results screens display explicit "analysis unavailable" states (never fake predictions).
- Phase numbers are labels, not a strict sequence. Where phases depend on each other, the **Dependencies** rows say so.

---

## Phase 1: Frontend Foundation

**Objectives:** set up the Next.js app shell, design system and public pages. No backend is needed.

**Tasks**

- Initialize Next.js (App Router), TypeScript (strict), Tailwind, shadcn/ui, Lucide and Motion. Configure ESLint and Prettier.
- Build the design tokens: dark navy/black, blue primary, cyan accent, typography scale, spacing, focus rings. Add a light-mode decision **[E]**.
- Build the layouts: public layout, authenticated app shell (sidebar and top bar), and a responsive breakpoint strategy.
- Build the static pages:
  - **Landing page**, with a scope and limitations section **[R]**.
  - **Research / About page**: team, supervisor, MEU, pipeline diagram, datasets "as reported", limitations. The metrics area shows "Not yet evaluated".
- Build UI primitives for later phases: the upload dropzone (UI only), status badges for every lifecycle state, empty, error and loading states, and the mask-overlay canvas component (tested against a clearly labelled synthetic fixture).
- Add the accessibility baseline (keyboard navigation, contrast, reduced motion).

**Deliverables:** a runnable frontend with public pages, an app-shell skeleton and a component library.

**Dependencies:** none.

**Acceptance criteria**

- `lint`, `tsc` and the build pass. Pages are responsive at mobile, tablet and desktop widths.
- No page shows a metric, prediction or price that is not sourced from data. Placeholders are visibly labelled.
- Scope and limitation text matches `PROJECT_UNDERSTANDING.md` §4.
- Lighthouse accessibility score of at least 90 on public pages **[E target]**.

## Phase 2: Backend and Database

**Objectives:** set up the FastAPI service, PostgreSQL schema, storage abstraction and API contract.

**Tasks**

- Scaffold FastAPI with the `api / services / db / schemas` layers, settings, structured logging and Problem Details errors.
- Add Docker Compose for PostgreSQL (and optionally MinIO).
- Write the SQLAlchemy models and **first Alembic migration** for the core entities (`DATABASE_DESIGN.md`).
- Build the storage abstraction (local filesystem and S3-compatible backends).
- Add the health endpoint and OpenAPI generation, and generate the typed TypeScript client into the frontend.
- Set up the test infrastructure: pytest, a transactional test DB, factories that contain **no predictions**.

**Deliverables:** a running API, a migrated database, OpenAPI documentation and a generated client.

**Dependencies:** Phase 1 only for wiring up the client. The backend can otherwise be built in parallel.

**Acceptance criteria**

- `alembic upgrade head` and `downgrade` work on a clean database.
- The health endpoint reports DB and storage readiness.
- The ruff, mypy and pytest suites pass.
- The OpenAPI-generated TS client compiles in the frontend.

## Phase 3: Authentication and Inspection Management

**Objectives:** user accounts, vehicles, inspection CRUD and secure multi-image upload.

**Tasks**

- Auth: register, login, logout and refresh. Argon2id, cookie sessions, CSRF protection and rate limits.
- Object-level authorization on every resource.
- Vehicles: optional make, model and year (no plate or VIN required).
- Inspections: create, list (paginated, filterable), view, rename and delete. Enforce the lifecycle `DRAFT → READY`.
- Image ingest pipeline: size and count limits, decode verification, EXIF orientation and stripping, SHA-256, thumbnails, rejection reasons.
- `submit` endpoint: returns `ANALYSIS_UNAVAILABLE` (409) while no model is active. Nothing is fabricated.
- Frontend: auth pages, dashboard (the user's real counts), new-inspection flow, history and image management.

**Deliverables:** a working account and inspection flow with stored, sanitized images.

**Dependencies:** Phase 2.

**Acceptance criteria**

- User A can never read, modify or delete user B's inspections or images. Automated tests cover this.
- Uploaded files that are not images, or are corrupted or oversized, are rejected with specific error codes.
- Stored images contain no EXIF GPS data (a test asserts this).
- Deleting an inspection removes its DB rows and its stored files.
- Submitting without an active model produces a clear, honest message in the UI.

## Phase 4: Inspection Results UI and Reporting

**Objectives:** build the results viewer, report snapshot and PDF export against the **real result schema**, while no real results exist yet.

**Tasks**

- Finalize the result contracts (`inference/contracts.py`) and the results API response shape.
- Results viewer:
  - Per-image tabs and a mask overlay (parts and damage toggles, opacity, legend).
  - A card for each damage: class, confidence, associated part or association status, damage ratio, severity or "Not calibrated", cost or the reason it is missing.
- Report snapshot service: an immutable JSON snapshot of a run, with a template version, disclaimers, the model versions used and a per-image breakdown.
- PDF export. Run a spike comparing WeasyPrint in a container against ReportLab, then implement the chosen one.
- Report page and history integration.
- Test with **synthetic fixtures inserted only into the test database**, watermarked "SYNTHETIC FIXTURE" in rendered output.

**Deliverables:** a results viewer and a report/PDF pipeline that are ready for real data.

**Dependencies:** Phase 3. Contract design benefits from early Phase 5 findings (real class lists).

**Acceptance criteria**

- Every missing or uncertain state renders explicitly, with no blank or zero-valued stand-ins.
- The PDF contains the model versions, timestamps, scope disclaimers and per-image findings, and matches the on-screen snapshot.
- Fixture data cannot be reached from production code paths (tested).
- The report does not sum costs across images unless the aggregation rule (U17) has been decided.

## Phase 5: Dataset Auditing and Preparation (start early, in parallel with Phase 1)

**Objectives:** obtain the real datasets, verify them against the report, and prepare reproducible splits. Start collecting the cost and severity reference data.

**Tasks**

- **Acquire** the Car Parts (vehicle-parts subset) and VehiDE datasets. Record the source URL, licence, version and download date.
- **Audit**, with scripts that write reports into `ml/reports/`:
  - Image counts.
  - Annotation format and directory layout.
  - The actual class list and its index mapping.
  - Instances per class.
  - Image-size distribution.
  - Corrupted files and invalid or degenerate polygons.
  - Exact and near duplicates (perceptual hash).
  - Compare everything with the reported figures (998 / 21 classes; 13,945 / >32k / 8 categories) and **document any discrepancy rather than "correcting" the report**.
- **Decide (U3, U4, U5):** the class taxonomy, how to treat "non-damage", and whether to use an official split or a stratified 80/10/10 re-split **[R]**. Prevent leakage across splits by grouping near-duplicates.
- **Convert** the annotations to the format of the chosen training framework. Write a conversion validation step that overlays rendered masks on a sample.
- **Freeze the splits** as versioned manifest files (image IDs and hashes).
- **Taxonomy alignment (U18):** map the part classes, damage classes and cost-dataset vocabulary.
- **Cost dataset (U12, U13):**
  - Define the record schema and collection protocol: part, damage type, severity, repair action, cost, currency, date, source type, and any vehicle context.
  - Obtain the supervisor's approval of the protocol.
  - Begin collection with voluntary, anonymized contributors **[R Ethics]**.
- **Severity reference set (U10):** define the reviewer protocol, the source images and the labelling guide. Begin manual review.
- **End-to-end test set (U16):** decide how to obtain images that have joint part, damage and severity ground truth. One option is to annotate parts on a subset of the VehiDE test images. Raise this with the supervisor.

**Deliverables:** audit reports, a dataset card per dataset, frozen split manifests, conversion scripts, the cost-data schema and protocol, and the severity labelling guide.

**Dependencies:** none for the image datasets. Supervisor input is needed for U10, U12 and U16.

**Acceptance criteria**

- All reported dataset statistics are either confirmed or have documented discrepancies.
- Splits are reproducible: re-running the scripts produces identical manifests and hashes. There is no overlap of images or near-duplicates across splits.
- Converted annotations pass visual spot checks and automated validity checks.
- The cost-data and severity-reference protocols are written down and approved.

## Phase 6: Model Training and Evaluation

**Objectives:** select and train the Stage 1 and Stage 2 models experimentally, calibrate severity, and train and evaluate the cost model. Every number must be produced by code.

**Tasks**

- **Experiment tracking:** record the config, seed, code commit, library versions, hardware and dataset manifest hash for every run (MLflow, or W&B, or structured JSON files **[E]**).
- **Stage 1 (parts):** choose candidate segmentation architectures **(U1, U2)**, train on the frozen split, and tune on the validation split only. Evaluate once on the test split with IoU, precision, recall, F1 and mAP **[R]**, plus per-class analysis.
- **Stage 2 (damage):** the same process on VehiDE, with instance segmentation **[R]**.
- **Stage 3:** implement the association algorithm and tune its parameters (U6–U8) on validation data that has joint ground truth (from Phase 5, U16).
- **Stage 4:** calibrate the severity thresholds on a calibration subset of the manually reviewed reference cases, then evaluate on a held-out subset with the chosen metric (U9, U11). Record agreement between reviewers.
- **Stage 5:** train the cost regressors (XGBoost and simple baselines) on the cost dataset. Evaluate with MAE, RMSE and R² **[R]**. Run the H3 ablation: with and without the severity features.
- **H2 baseline (U15):** define and run it.
- **End-to-end evaluation [R]:** run on unseen test images with predicted, not ground-truth, intermediates. Analyse failure cases (missed damage, misclassification, boundaries, association, propagated errors) for RQ5 and H5.
- **Export** the model artifacts, class maps, preprocessing specs and evaluation reports for the registry.

**Deliverables:** trained artifacts, generated evaluation reports, a calibrated severity config with its calibration report, a cost model with its report, an ablation report, and an end-to-end error analysis. Together these feed report Chapters 4–6.

**Dependencies:** Phase 5.

**Acceptance criteria**

- Every reported metric can be traced to a run ID and a generated report file. No metric is hand-entered.
- The test split was used only for final evaluation, and this is logged.
- Severity thresholds have a documented calibration procedure and held-out evaluation. Until then the system stays "uncalibrated".
- The results are reproducible from the recorded configuration, within the variance caused by nondeterminism.

## Phase 7: AI Integration

**Objectives:** connect the evaluated models to the application through the inference worker and the model registry.

**Tasks**

- Implement the stage interfaces and framework adapters, including preprocessing that is identical to training (read from the exported spec).
- Model registry: register artifacts (hash, class map, metrics copied from the evaluation reports), and activate or retire versions (admin only).
- Inference worker: job claiming, model loading with hash verification and warm-up, per-image processing, a transactional write of results, heartbeat, timeouts and retries.
- Association, severity (with the versioned threshold config) and cost (with a versioned feature schema).
- Record full inference metadata on every run (see `AI_INTEGRATION_PLAN.md` §9).
- Remove `ANALYSIS_UNAVAILABLE` only for stages that have an active model.
- Parity test: worker output on the test images matches the offline evaluation pipeline output.

**Deliverables:** working end-to-end analysis of real uploads, with traceable results.

**Dependencies:** Phases 3, 4 and 6.

**Acceptance criteria**

- Worker predictions match offline evaluation predictions, for the same images, within numerical tolerance.
- Every stored result references a model version, a config version and an image hash.
- If any stage is missing or fails, the result shows explicit statuses, with no fabricated downstream values.
- Latency and memory are measured and documented on the target hardware.

## Phase 8: End-to-End Testing and Deployment

**Objectives:** validate the whole system, harden it and deploy a demonstrable instance.

**Tasks**

- E2E tests with Playwright: register → create inspection → upload → submit → results → report → PDF.
- Security review: authorization tests, upload fuzzing, headers, rate limits, dependency audit.
- Performance: concurrent uploads and worker throughput.
- Accessibility and responsive QA.
- Containerize the frontend, API and worker. Set up CI (lint, type checks, tests, migration check, build). Deploy with managed PostgreSQL and object storage.
- Operational docs: runbook, environment variables, backup and restore, model update procedure, data-retention procedure.
- Final documentation for the report: architecture as built, limitations and threats to validity.

**Deliverables:** a deployed demo, a CI pipeline, test reports and operational documentation.

**Dependencies:** Phase 7, or Phase 4 for an "application-only" deployment without models.

**Acceptance criteria**

- The E2E suite passes in CI.
- There are no high-severity security findings left open.
- The deployed instance shows only results from registered, evaluated models. The disclaimers are present in the UI and the PDF.
- A fresh environment can be rebuilt from the documentation.

---

## Cross-Cutting Definition of Done [E]

- Code is reviewed, typed, linted and tested.
- Migrations are included for any schema change.
- No secrets are committed.
- No invented metrics, thresholds, prices or predictions appear anywhere: in code, seed data, UI copy or documents.
- Any deviation from the research methodology is written down in a decision log (`docs/decisions/`, ADR format **[E]**), with a reason, and discussed with the supervisor.
