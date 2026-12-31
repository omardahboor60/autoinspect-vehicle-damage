# Project status

Follows the 19 phases of the project's TODO checklist. Updated 26 December 2026.

**Definition of done:** a phase is DONE only when the work runs, its tests pass, and the evidence is
in the repository. A finished page without real data behind it is not done.

| Phase | Status | Evidence | Still missing |
|---|---|---|---|
| 00 Setup | DONE | Git repository, `ENVIRONMENT_BASELINE.md`, this page | |
| 01 Code audit | DONE | `PROJECT_AUDIT.md`, `frontend/e2e/pages.spec.ts` | |
| 02 Research match | DONE | `RESEARCH_TRACEABILITY.md` | Three questions for the supervisor |
| 03 Local data | DONE | `DATA_LICENSES.md`, `ml/reports/dataset_audit/`, class files in `ml/configs/splits/` | |
| 04 Data quality and split | DONE | `DATASET_VALIDATION.md`, `ml/reports/dataset_split/`, `ml/tests/` | |
| 05 Training environment | DONE | `MODEL_TRAINING.md`, `ml/scripts/train.py`, `ml/configs/train/`, `ml/notebooks/train_colab.ipynb`; setup test passed on CPU and on a Colab T4 GPU | |
| 06 Parts model | IN PROGRESS | `MODEL_TRAINING.md`; two runs trained; the second (`closeup-1`) is in use: validation mAP50 0.90, mask IoU 0.80, and much better on close-ups | One evaluation on the test photos |
| 07 Damage model | IN PROGRESS | `MODEL_TRAINING.md`; two runs trained; the first (`baseline-1`) stays in use: validation mAP50 0.41, mask IoU 0.44; larger pictures (`large-1`) brought no clear gain; both miss most small damages, dents and scratches | One evaluation on the test photos |
| 08 Damage-to-part matching | DONE | `backend/app/pipeline/association.py`, `backend/tests/test_pipeline.py`, `ml/scripts/calibrate_association.py`, `ml/reports/association/`; limits chosen and active: 69% right, 7% wrong, 25% left open in the validation test; team review of 57 linked real damages: 10 wrong part names | |
| 09 Severity | IN PROGRESS | `backend/app/pipeline/severity.py` and its tests; 60 cases rated by three people: limits on the damaged share do not reproduce the ratings, so a rule by damage type is active (`MODEL_TRAINING.md`) | Rule approved by the supervisor; ratings by a repair professional for large damages |
| 10 Repair cost | BLOCKED | | Real prices from workshops |
| 11 AI in the backend | IN PROGRESS | `backend/app/worker.py`, `backend/app/services/model_registry.py`, `backend/tests/test_worker.py`; the first trained models are registered; four photos gave the same results as the models alone | The final models |
| 12 Database and API | IN PROGRESS | 14 tables, result and report endpoints, API description with sign-in, one log line per request, backend tests | Test with PostgreSQL (12.05); SQLite is used today |
| 13 Frontend | IN PROGRESS | All pages with real data, analysis counts, checks at three screen sizes and for accessibility, browser tests | Results of the final models |
| 14 Reports | IN PROGRESS | `backend/app/services/report_pdf.py`, `report_service.py`, `backend/tests/test_reports.py`, `frontend/e2e/results-report.spec.ts`; layout 2 (26 December 2026): result on the first page, numbered colours, outline of the linked part | A person has to review a report with several real photos; optional LLM text |
| 15 Tests | IN PROGRESS | `TEST_RESULTS.md` | Tests with trained models and undamaged cars |
| 16 Security and operation | IN PROGRESS | `OPERATIONS.md`, locked versions, new installation tested | Decision how long photos are kept; speed with trained models |
| 17 Academic documents | IN PROGRESS | `DATASET_VALIDATION.md`, `MODEL_TRAINING.md`, `DEFENSE_NOTES.md` | Results of the models for Chapters 4 and 5 |
| 18 Delivery | TODO | | Depends on the phases above |

Both models have validation numbers only. There are no test numbers yet for any model.

## Waiting for people

- **GPU:** the development computer has no NVIDIA GPU. Training runs on Colab or Kaggle with a team member's
  Google account; the steps are in `ml/notebooks/`.
- **Severity:** someone with repair experience has to rate a sample of cases.
- **Cost:** real quotations from workshops. Without them the app shows the cost as unavailable.
- **CarDD:** needs supervisor approval and a signed licence.
