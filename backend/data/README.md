# backend/data (git-ignored, private)

- `autoinspect.db`: local SQLite database, created **only** by `python -m app.cli db upgrade`.
- `uploads/`: sanitised inspection images and thumbnails (never served statically).
- `backups/`: automatic SQLite copies taken before `db downgrade`.

Do not delete these by hand while the API is running. Uploaded vehicle photos are sensitive:
this folder is inside OneDrive, so consider setting `AUTOINSPECT_STORAGE_DIR` to a folder
that is not synced.