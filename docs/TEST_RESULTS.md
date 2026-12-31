# Test results

Run on 23 December 2026, and the backend and browser tests again on 25 December, on the development computer (`ENVIRONMENT_BASELINE.md`).

**These tests show that the software works, not that the predictions are good.** The automatic
tests of the analysis use stand-in models that return fixed shapes.

## Results

| Tests | Command | Result |
|---|---|---|
| Backend | `python -m pytest` in `backend` | 275 passed, 2 skipped |
| Real model library, untrained weights | `ml\.venv\Scripts\python.exe -m pytest tests/test_segmenter.py` in `backend`, with the backend packages added | 4 passed |
| Data and training scripts | `python -m pytest tests` in `ml` | 23 passed |
| Website in a real browser with a real backend | `npm run test:e2e` in `frontend` | 10 passed |
| Code style and types | `ruff`, `mypy`, `tsc`, `eslint`, `prettier` | no findings |
| New installation from a copy of the repository, following the README | see below | works |

Skipped in the backend: a test with symbolic links, which Windows does not allow here, and the model library
test, which is run separately as shown.

**First trained models in the website, 25 December 2026.** The first parts and damage model were registered as
described in `backend/README.md`. In a real browser, four validation photos were uploaded and analysed (4.5 s
together, with the models already loaded) and a PDF was created. All stored detections (class and score) were the
same as those of the models run alone on the stored photos. Damage was shown without a part, because the matching
limits are not chosen. This run found issues A-18 and A-19 in `PROJECT_AUDIT.md`.

**New installation.** A fresh copy was installed with the locked versions. The database, photos and key
were moved to another folder in `backend/.env`. Before the database was created, `/health/ready` answered `503`,
afterwards `200`. Registration, upload, restart and deletion worked, no photo file was left, nothing was written to
`backend/data/`, and the log contained neither the email address nor the search text. The website was built from
the same copy.

## What is covered

| Checklist | Covered by | State |
|---|---|---|
| 15.01 Broken data, unknown classes | `ml/tests/test_prepare_datasets.py`, `ml/reports/dataset_audit/` | Done |
| 15.02 Masks return to the size of the photo | `test_segmenter.py`; mask position in `results-report.spec.ts` | Done |
| 15.03, 15.04 Damage ratio and matching | `test_pipeline.py` | Done |
| 15.05 Missing, changed or wrong model file | `test_worker.py` | Done |
| 15.06 One prediction per model | `test_segmenter.py` | Untrained only |
| 15.07 Whole chain | `test_worker.py`, `results-report.spec.ts` | Automatic with stand-in models; once by hand with the first trained models |
| 15.08 Create, list, delete, files removed | `test_resources.py`, `test_image_api.py` | Done |
| 15.09 Failures of model, worker and storage | `test_worker.py`, `test_image_api.py` | Done |
| 15.10 Harmful uploads | `test_image_api.py`, `security.spec.ts` | Done |
| 15.11 PDF with several photos and Arabic text | `test_reports.py`, and a person looked at the file | Done |
| 15.12, 15.13 Browser against the real API; everything again after a change | `frontend/e2e/` | Done |
| 15.14 Undamaged cars | A run without findings works | Needs photos and a trained model |
| 15.15 Several damages on one photo | `test_pipeline.py`, `test_worker.py` | Done with stand-in models |
| 15.16 to 15.18 Rare classes, error chain, metrics | | Needs trained models |

Every page is also checked at 360, 768 and 1366 px, and with axe for accessibility problems (WCAG 2 A and
AA). Axe finds only part of the possible problems; nobody has tested the site with a screen reader yet.

## Problems that block a release

1. The models have no test results yet, and the damage model misses many damages (`MODEL_TRAINING.md`).

There is no known error that prevents uploading a photo, saving a result or creating a report. Smaller open
points are in `PROJECT_AUDIT.md`.
