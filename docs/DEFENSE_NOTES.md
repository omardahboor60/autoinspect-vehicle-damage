# Notes for the thesis and the defence

State on 23 December 2026. Answers that need results say so. Do not present planned results as measured.

## Limitations

| Limitation | Effect |
|---|---|
| No photo has labels for part, damage, severity and price together | The whole chain cannot be measured with the two datasets alone |
| VehiDE has no undamaged cars | False alarms on undamaged cars are unknown |
| Some labels are wrong, for example a front wheel labelled as a back wheel | Limits the score any model can reach |
| Car Parts has only 998 photos | Rare parts have few examples |
| Fine scratches are hard to see | More missed damage |
| A photo is flat | Angle and distance change the damage ratio; the same dent can give two values |
| The same damage on two photos is counted twice | The report shows results per photo and gives no total |
| Only the visible outside is assessed | Nothing about hidden or mechanical damage, or whether the car is safe |
| Repair prices differ by workshop, brand and date | A price model gets old and only fits the region of its data |
| The data is not from Jordan | Results on local cars and photos may be lower |

## Evidence for Chapter 4

| Content | Source | State |
|---|---|---|
| Data, split, photos left out | `DATASET_VALIDATION.md`, `ml/reports/` | Ready |
| Training settings and metrics | `MODEL_TRAINING.md` | Settings ready, results missing |
| Results of the parts and damage models | `metrics_val.json`, `metrics_test.json` of the final runs | Missing: training |
| Matching limits | Calibration report | Missing: needs predictions |
| Severity limits | `ml/reports/severity/calibration.json` | Tested: the damaged share alone does not give the categories; a rule by damage type is used, without a claimed accuracy |
| Repair cost (MAE, RMSE, R²) | Price data | Missing: needs quotations |
| Whole chain and passing on of errors | Photos labelled by the team | Missing |
| Working application | `TEST_RESULTS.md` | Ready, with stand-in models |

Notes for Chapter 5 are written after the results. Already certain future work: undamaged photos, photos
from Jordan, joining the same damage across photos, and prices from several workshops.

## Demonstration (about 5 minutes)

Before: start the API, the website and, with trained models, the worker. Use a photo of your own car.
Prepare one finished inspection in case the worker is slow.

1. Register and open the dashboard. Show the state of every step.
2. Create an inspection and upload two photos. Try a text file renamed to `.jpg`: it is refused.
3. Mark it as ready and request the analysis. Show that the page updates by itself.
4. Open the results: damage, part, ratio, and the message where a value is not available.
5. Create the report and open the PDF.
6. Stop the API and reload: the page says that the backend is offline and shows no old numbers.

**Without trained models** step 3 cannot be shown. The page then says that analysis is not available. Say
this openly; the stand-in models are only for automatic tests.

## Likely questions

**Why two models?** No dataset labels parts and damage on the same photo. Two models can also be trained,
tested and replaced separately. The price is that errors add up.

**How is severity calculated?** By a rule on the damage type: scratch minor; dent, tear and puncture moderate;
broken glass, broken lamp and missing part severe. We first tested limits on the damaged share against 60 cases
rated by three people, and they did not work. The share is shown next to the category. It is a rule we set, not a
trained model, so we claim no accuracy for it.

**How did you avoid data leakage?** The published VehiDE split has the same cars in training and
validation. We made a new split that keeps every car on one side, and checked it for identical and similar
photos. Photos of unknown cars are used only for training. A small risk remains
(`DATASET_VALIDATION.md`).

**How do you know that the test result is fair?** Every choice, including the confidence threshold, is made
on validation photos. The script allows one evaluation on the test photos.

**What happens when the part is unclear?** The damage is shown without a part. It is not given the nearest
one.

**Where do the repair prices come from?** There are none yet, so no price is shown. They have to come from
real quotations.

**Can this replace an expert?** No. It sees only the outside, in photos. It is not a quotation, a safety
check or an insurance decision.

**Does a language model write the report?** No. The report contains only stored results. The abstract
mentions one, Chapter 3 does not; this is an open question for the supervisor.

**What if somebody uploads a harmful file?** Files are recognised by their content, checked for size before
they are opened, and saved again as a new picture without the original metadata.

## Sources to cite

| Used | Licence |
|---|---|
| VehiDE dataset, two papers in `DATA_LICENSES.md` | Research and teaching only; citation required |
| Car Parts dataset, Humans in the Loop | CC0; citation as good practice |
| Ultralytics YOLO26 | AGPL-3.0; a closed product needs another licence |
| FastAPI, SQLAlchemy, Pydantic, Next.js, React | MIT |
| Pillow | MIT-CMU |
| fpdf2; uharfbuzz; DejaVu fonts | LGPL-3.0; Apache-2.0; free font licence |

**Use of AI tools:** Claude Code was used to write code, tests and documents in this repository. Check the
university's rules and declare it in the thesis the way they ask. The team has to be able to explain every
part of the code.
