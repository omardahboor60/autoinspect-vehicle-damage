# Research traceability

Links the research (`AutoInspect_AI_Research.docx`, Chapters 1 to 3) to code, tests and results.
State on 23 December 2026 (checklist phase 02).

**Source:** R = written in the research. E = engineering decision of the team, not in the research.
**State:** *built* means the code exists and is tested. It does not mean that a trained model exists:
the models have validation results only, so no research question can be answered today.

## Requirements

| Requirement | Source | Code | Test | State |
|---|---|---|---|---|
| Two separate image datasets, one model each: Car Parts for parts, VehiDE for damage | R, Ch. 3 data | `ml/configs/train/` | `ml/tests/test_prepare_datasets.py` | Built |
| Inspect data for broken, invalid and duplicate samples | R, Ch. 3 preprocessing | `ml/scripts/audit_datasets.py` | Reports in `ml/reports/dataset_audit/` | Done |
| Split 80/10/10 without leakage | R, 3.3.3 | `ml/scripts/prepare_datasets.py` | `test_frozen_manifest`, `test_groups_are_never_divided_and_shares_are_met` | Done |
| Keep photos of one vehicle in the same subset | E | same | same | Done |
| Test images only for the final evaluation, with the threshold from validation | R, Ch. 3 validity | `ml/scripts/train.py` | `test_test_split_is_used_once_per_run` | Built |
| Part segmentation | R, Ch. 3 | `backend/app/pipeline/segmenter.py` | `backend/tests/test_segmenter.py` | Built, not trained |
| Damage instance segmentation with type | R, Ch. 3 | same | same | Built, not trained |
| YOLO26-seg as the framework | E (the research names none) | `ml/configs/train/` | Setup test only | Chosen |
| Damage belongs to the part with the strongest valid overlap | R, Ch. 3 | `backend/app/pipeline/association.py` | `test_damage_inside_one_part_is_assigned` | Built |
| Uncertain cases are not forced to a part | R, Ch. 3 | same | `test_unclear_damage_is_never_given_a_part` | Built |
| "Valid" = minimum coverage and minimum lead over the next part | E | same | `test_limits_have_no_defaults` | Built, limits not chosen |
| Damage ratio = Area(Damage ∩ Part) / Area(Part) | R, Ch. 3 | `backend/app/pipeline/severity.py` | `test_ratio_without_calibration_has_no_category` | Built |
| Minor, Moderate, Severe with calibrated limits | R, Ch. 3 | same | `test_category_appears_only_with_calibrated_limits` | Built, limits not calibrated |
| Repair cost by regression on part, type, severity and repair action | R, Ch. 3 | Data contract only (`CostResult`) | `test_contracts.py` | Not started: no price data |
| Structured report | R, Ch. 1 | `backend/app/services/report_service.py`, `report_pdf.py` | `test_reports.py` | Built |
| Report text by a language model | R, Abstract only; not in Ch. 3 | None | None | Not built, see below |
| Whole pipeline on unseen images without inserting true labels | R, Ch. 3 | `backend/app/pipeline/analyze.py` passes predictions only | `test_full_run_links_damage_and_reports_the_ratio_only` | Built, evaluation not run |
| No safety, hidden-damage or insurance statement | R, Ch. 1 scope | `DISCLAIMERS` in `report_service.py` | `test_report_snapshot_requires_disclaimer_and_has_no_total` | Built |

## Evaluation

| Stage | Metrics in the research | Data | State |
|---|---|---|---|
| Parts | Precision, recall, F1, IoU, mAP | Car Parts test subset | Script ready |
| Damage | Precision, recall, F1, IoU, mAP, per class | VehiDE test subset | Script ready |
| Matching | None named; E: share of correctly linked damages | Photos where a person marked the part | Data missing |
| Severity | Checked against manually reviewed cases; no metric named | Rated cases | Data missing |
| Cost | MAE, RMSE, R² | Separate test part of the price data | Data missing |
| Whole pipeline | Error analysis, no metric named | Photos with part, damage, severity and price | Data missing |

## Research questions and hypotheses

| Item | What is needed |
|---|---|
| RQ1, H1 | Trained part and damage models, test metrics |
| RQ2, H2 | Rated severity cases, and a simpler method to compare with (for example the damage type alone) |
| RQ3, H3 | Price data, and the same regression with and without severity |
| RQ4, H4 | The application; the comparison with damage detection alone has to be described |
| RQ5, H5 | The jointly labelled photos from the last row of the evaluation table |
| RQ6 | Error analysis on photos with poor light, reflections and unusual angles |

## Rules that follow from the research

- **Missing stays missing.** A result that could not be produced is shown as unavailable with a reason.
- **Severity plan.** An expert rates a sample of cases without seeing the ratio. The limits are chosen on
  one part of the cases and checked on the other. A second person rates some of them, to measure how
  much people agree.
- **Price data.** One row per case: part, damage type, severity, repair action, price in JOD, date, and
  an anonymous workshop number. Participation is voluntary and no names are stored.
- **Language model.** If one is added, it may only reword the stored results: no new damage, part,
  category or price. The report must also work without it, as it does now.

## Questions for the supervisor

1. Is the report without a language model acceptable? The Abstract mentions one, Chapter 3 does not.
2. No dataset has part, damage, severity and price for the same photo. Is a small set labelled by the team
   enough for RQ5?
3. Which metric should be used for severity?

The full list of open decisions is in `PROJECT_UNDERSTANDING.md`, section 10.
