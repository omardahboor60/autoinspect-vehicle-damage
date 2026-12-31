# AutoInspect AI

Graduation research project: AI-assisted assessment of **visible exterior vehicle damage**
from photographs (vehicle-part segmentation, damage segmentation, damage-to-part association,
damage-ratio severity, repair-cost estimation, structured report).

> **Status:** accounts, inspections, private photo uploads, the analysis queue, stored results and PDF
> reports work locally. First models are trained, but they are not in the repository; until they are
> registered (`backend/README.md`), analysis is reported as unavailable (`503 ANALYSIS_UNAVAILABLE`). The application never shows simulated detections, severity
> categories, costs or metrics. Progress: `docs/PROJECT_STATUS.md`.

## Repository layout

```
frontend/   Next.js 16 app (UI, typed API client, Playwright E2E)    → frontend/README.md
backend/    FastAPI + SQLAlchemy + Alembic, SQLite, private storage  → backend/README.md
ml/         dataset checks, split, training and evaluation scripts   → ml/README.md
docs/       research report (source of truth) and planning documents
```

| Document | Content |
| --- | --- |
| `docs/PROJECT_UNDERSTANDING.md` | Scope, pipeline, open decisions U1–U20 |
| `docs/SYSTEM_ARCHITECTURE.md` | Architecture. §15 local SQLite adaptation, §16 auth and data access |
| `docs/DATABASE_DESIGN.md` | Schema. §6 covers SQLite notes and the PostgreSQL path |
| `docs/API_CONTRACTS.md` | REST and AI result contracts |
| `docs/AI_INTEGRATION_PLAN.md` | Model integration rules |
| `docs/DEVELOPMENT_ROADMAP.md` | Phases |
| `docs/PROJECT_STATUS.md` | Progress of the 19 phases and what is missing |
| `docs/PROJECT_AUDIT.md`, `docs/TEST_RESULTS.md` | Known issues, tests and their results |
| `docs/RESEARCH_TRACEABILITY.md` | From the research to code, tests and results |
| `docs/DATASET_VALIDATION.md`, `docs/DATA_LICENSES.md` | Data, split, licences |
| `docs/MODEL_TRAINING.md` | Training settings and metrics |
| `docs/OPERATIONS.md` | Running, limits, logs, backup, how long data is kept |
| `docs/DEFENSE_NOTES.md` | Limitations, demonstration, likely questions |
| `docs/STEP_2_BACKEND_REPORT.md` | Step 2 report (backend foundation) |
| `docs/STEP_3_IMPLEMENTATION_REPORT.md` | Step 3 report (auth, inspections, uploads, integration) |

## Run everything locally (Windows PowerShell)

Requirements: **Python 3.11+** (tested with 3.14), **Node.js 20.9+**. No Docker, database
server or cloud service.

**1. Backend** (terminal 1):

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -c requirements.lock -e ".[dev]"
.\.venv\Scripts\python -m app.cli db upgrade        # creates/updates backend/data/autoinspect.db
.\.venv\Scripts\python -m app.cli serve --reload    # http://localhost:8000  (docs: /docs)
```

**2. Frontend** (terminal 2):

```powershell
cd frontend
npm install
npm run dev                                         # http://localhost:3000
```

Open <http://localhost:3000/register>, create an account and start an inspection. Use
`localhost` for both servers (or `127.0.0.1` for both): session cookies are SameSite, so the
frontend and the API must share the host name.

**After the installation**, double-click `start-site.cmd` in the project folder: it starts the API, the
website and the analysis worker, then opens the site. `stop-site.cmd` stops all three.

There are no default or demo accounts. Every account you register is a normal user.

## Communication

```
Browser → Next.js (localhost:3000) → fetch (credentials) → FastAPI (localhost:8000/api/v1) → SQLite + private storage
```

- Base URL: `NEXT_PUBLIC_API_BASE_URL` (frontend). Default: the page's host name on port 8000.
- Authentication: HttpOnly session cookies set by the API, rotating refresh tokens, and a
  session-bound CSRF token for every state-changing request. Nothing secret is stored in
  `localStorage`/`sessionStorage`.
- CORS: only origins in `AUTOINSPECT_CORS_ORIGINS` (default `http://localhost:3000`,
  `http://127.0.0.1:3000`). CORS is not used as an authentication mechanism.
- Errors: RFC 9457 problem details with a stable `code` and `request_id`.

## Quality checks

```powershell
cd backend;  .\.venv\Scripts\python -m pytest; .\.venv\Scripts\ruff check .; .\.venv\Scripts\ruff format --check .; .\.venv\Scripts\python -m mypy; .\.venv\Scripts\python -m app.cli db check
cd frontend; npm run check; npm run build; npm run test:e2e
```

`npm run test:e2e` starts its own backend (temporary database and storage in the OS temp
folder) on port 8100 and a production build on port 3100, using the installed Microsoft Edge.
It never touches `backend/data`.

## Privacy and synced folders

Vehicle photos can show licence plates, people and locations. Uploaded images are
EXIF/GPS-stripped, stored privately (never served statically, only after an ownership check) and
git-ignored.

By default the SQLite database, uploaded photos, backups and the development signing key live in
`backend/data/`. **If the project is in a folder synced by OneDrive, Dropbox or iCloud** (on many
Windows computers the Desktop is), copies of them are uploaded, and an open SQLite file can be locked.
Point the runtime data at another folder in `backend/.env`:

```
AUTOINSPECT_DATABASE_URL=sqlite:///C:/AutoInspectData/autoinspect.db
AUTOINSPECT_STORAGE_DIR=C:/AutoInspectData/uploads
AUTOINSPECT_BACKUP_DIR=C:/AutoInspectData/backups
AUTOINSPECT_SECRET_KEY_FILE=C:/AutoInspectData/.secret_key
```

Then run `python -m app.cli db upgrade` again. Existing data in `backend/data/` is not moved
automatically; move it yourself (with both servers stopped) if you want to keep it.

## Team

Graduation project by a team of two, including Omar Dahboor. Supervised by Dr. Duaa Mehiar, Middle East University.

The research report is not included in this repository, although some documents refer to it.

## AI use

Claude Code (Anthropic) was used to write code, tests and documents in this repository.
