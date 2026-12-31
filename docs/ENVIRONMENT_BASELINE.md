# Environment baseline

Read from the development computer on 23 December 2026.

| Item | Value |
|---|---|
| System | Windows 11 Pro, build 26300 |
| Processor | Intel Core i5-1135G7, 4 cores / 8 threads |
| Memory | 7.7 GB |
| Graphics | Intel Iris Xe (integrated). No NVIDIA GPU, so no CUDA |
| Python | 3.14.11 |
| Node.js | 26.15.1 |
| Git | 2.56.1 |
| Database | SQLite. PostgreSQL and Docker are not installed |
| Backend | FastAPI 0.168.4, SQLAlchemy 2.0.59, Alembic 1.20.1, Pydantic 2.14.4, Pillow 13.0.0 |
| Frontend | Next.js 16.5.3, React 19.3.1, Playwright 1.66.1 |
| Training | Ultralytics 8.4.254 in `ml/.venv`; see `ml/requirements-train.txt` |

This computer can prepare data, run the application and run a setup test of the training script. It
is not suitable for real training; that needs a GPU, for example on Colab.

The checks that ran on this computer are in `TEST_RESULTS.md`.
