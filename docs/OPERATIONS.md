# Operations

How to run, check, back up and limit the application. Installation is in the main `README.md`.

**Readiness:** AutoInspect AI is an academic prototype. It was run on one Windows computer with SQLite.
It has not been tested on a public server, with PostgreSQL, under load or by an outside security
tester. Do not put it on the internet as it is.

## Programs

| Program | Command (from `backend/` or `frontend/`) | Needed for |
|---|---|---|
| API | `.\.venv\Scripts\python -m app.cli serve` | Everything |
| Website | `npm run build`, then `npm run start` | Pages |
| Worker | `.\.venv-worker\Scripts\python -m app.cli worker` | Analysis; needs registered models (`backend/README.md`) |

On Windows, `start-site.cmd` in the project folder starts all three (the website in development mode)
and opens the site; `stop-site.cmd` stops them. Their output is in `backend/data/logs/` and is replaced
at every start. Stopping during an analysis interrupts it.

Docker is not used: there are three programs and one database file on one computer, so it would add
work without a benefit. It becomes useful together with PostgreSQL or a server.

## Is it working?

| Address | Meaning |
|---|---|
| `/api/v1/health` | The API answers. Nothing else is checked. |
| `/api/v1/health/ready` | `200` when the database, its version and the photo storage are fine, otherwise `503` with the reason |
| `/api/v1/system/status` | Active models, missing pipeline steps and the queue |

`queue.waiting` above 0 with an `oldest_waiting_since` that keeps getting older means that no worker is
running. Requests are not lost; they are processed when a worker starts.

## Settings

All settings are in `backend/.env.example` and `frontend/.env.example`, with their default values.
`AUTOINSPECT_ENVIRONMENT=production` requires a secret key and uses cookies over HTTPS only.
`AUTOINSPECT_CORS_ORIGINS` must list the exact address of the website; `*` is refused.

## Limits

| Limit | Value | Setting |
|---|---|---|
| File size | 15 MB | `AUTOINSPECT_MAX_UPLOAD_BYTES` |
| Pixels per photo, checked before the photo is opened | 40 million | `AUTOINSPECT_MAX_IMAGE_PIXELS` |
| Side length | 256 to 12,000 px | `AUTOINSPECT_MIN_IMAGE_SIDE_PX`, `AUTOINSPECT_MAX_IMAGE_SIDE_PX` |
| Photos per inspection | 20 | `AUTOINSPECT_MAX_IMAGES_PER_INSPECTION` |
| Unfinished analyses per inspection | 1 | fixed |
| Analyses at the same time | 1 per worker | number of workers started |
| Attempts per analysis | 3; a silent worker is given up after 15 minutes | fixed |
| Failed sign-ins | 5 per email and 20 per address in 15 minutes | `AUTOINSPECT_LOGIN_*` |

## Speed and memory

Measured on the development computer (`ENVIRONMENT_BASELINE.md`), without a graphics card.

| What | Result |
|---|---|
| One model (`yolo26s-seg`, 640 px), one photo | 162 ms median, 185 ms slowest of 20 |
| Memory of that process, highest value | 464 MB |
| Upload of one photo of 12 megapixels (7.4 MB), checked and saved | 0.4 s |
| PDF report with 20 photos of 12 megapixels | 6.5 s |

The model was **untrained** and the picture was generated, so it found nothing and drew no masks. Real
photos take longer, and an analysis uses two models. Repeat it with the trained weights and photos:

```powershell
ml\.venv\Scripts\python.exe ml\scripts\benchmark.py <best.pt> --photos <folder>
```

## Logs

Both programs write to the terminal. Every API request gives one line:

```
2026-12-23 23:19:38,763 INFO autoinspect.http: GET /api/v1/inspections/<id> 200 12ms request_id=<id>
```

The website shows the same `request_id` with an error, so a problem can be found in the log. The worker
logs the run, the inspection and the versions of both models. Photos, passwords, email addresses, cookies
and search text are not logged. Start the API with `app.cli serve`: when `uvicorn` is started directly,
its own log also contains search text.

## Personal data and how long it is kept

| Data | Kept until |
|---|---|
| Account | The user deletes it in the settings; everything below goes with it |
| Inspection, photos, results, reports | The user deletes the inspection, or the photo |
| Location and camera data in photos | Never stored; removed during upload |
| PDF files | Never stored; drawn when they are downloaded |
| Sign-in sessions with the browser name | Valid for 7 days; the expired entry stays until the account is deleted |
| Database copies | Someone deletes them by hand from the backup folder |

**Nothing is deleted automatically.** How long real photos may be kept has to be decided by the team and
the supervisor before anyone outside the team uses the application.

Number plates and faces in uploaded photos are **not** blurred. Only the owner of an inspection can open
its photos. Use photos of your own cars for demonstrations, or cover the plate.

## Backup and restore

1. Stop the API and the worker.
2. Copy the database file, the `uploads` folder and the `models` folder together (default: `backend/data/`).
3. To restore, stop both programs, put the three back and run `python -m app.cli db upgrade`.

`db upgrade` and `db downgrade` first write a copy of the database to `backend/data/backups/`. That copy
does not contain photos.

## When something fails

| Sign | Cause | What to do |
|---|---|---|
| "Backend offline" on the website | API not running, or another host name | Start it; use `localhost` for both |
| `503` from `/health/ready`, "Database not initialised" | New database | `python -m app.cli db upgrade` |
| Analysis stays "waiting" | No worker | Start the worker |
| Analysis failed, `worker_lost` | The worker stopped three times, often too little memory | Check the worker log, request it again |
| Analysis failed after a model file changed | The stored checksum no longer fits | Register the model again |
| `pending_cleanup_files` above 0 after deleting | A file was in use | `python -m app.cli storage orphans --delete` |
