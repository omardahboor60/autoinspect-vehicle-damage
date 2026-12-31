# Model training

Two runs of the parts model and one of the damage model are trained and measured on the validation photos.
**No model has been measured on the test photos yet.** Results are added only from the files that the
script writes.

## Two models

| | Vehicle parts | Damage |
|---|---|---|
| Data | Car Parts, 798 / 100 / 100 photos | VehiDE v2, 10,636 / 1,361 / 1,361 photos |
| Classes | 21 | 7 |
| Settings file | `ml/configs/train/car_parts.yaml` | `ml/configs/train/vehide.yaml` |

They are separate because no dataset has both labels on the same photo.

## Starting settings

| Setting | Parts | Damage |
|---|---|---|
| Model | `yolo26s-seg.pt`, pretrained | the same |
| Epochs, stop without improvement after | 100, 25 | 80, 20 |
| Image size, batch | 640, 16 | 640, 16 |
| Seed | 0, repeatable mode on | the same |
| Colour change (hue, saturation, brightness) | 0.015, 0.5, 0.4 | 0.01, 0.4, 0.3 |
| Rotation, shift, scale | 5°, 0.1, 0.4 | 5°, 0.1, 0.3 |
| Left-right flip, mosaic | 0.5, 1.0 | 0.5, 0.5 |

The optimizer and learning rate are the library's automatic choice. These are starting values and not the
result of a search. Colour changes are smaller for damage because scratches are thin and low in contrast.

## Steps

1. Follow `ml/notebooks/train_colab.ipynb`: setup test, training, evaluation on validation photos.
   `ml/notebooks/train_kaggle.ipynb` does the same on Kaggle, for when Colab gives no graphics card. The
   script, photos, split and seed are the same; small differences between two runs are still normal.
2. Compare runs on the validation photos only, and change one thing at a time.
3. When every choice is made, evaluate the final run **once** on the test photos. The script refuses a
   second time.
4. Register the run in the application (`backend/README.md`), using the threshold from
   `metrics_val.json`.

Every run folder has a `run.json` with the settings, seed, split and data checksums, code version, library
versions and graphics card.

## What is measured

| Metric | Meaning |
|---|---|
| Precision | Share of the found objects that are right |
| Recall | Share of the labelled objects that were found |
| F1 | Both in one number |
| mAP50, mAP50-95 | Precision over all thresholds, at a mask overlap of 50%, and averaged over 50 to 95% |
| Mask IoU | Shared pixels divided by the pixels in the label or the prediction, summed over all photos of the split, per class, then averaged over the classes |

An object counts as found when its mask overlaps the label by at least 50%.

**The threshold.** Precision, recall, F1 and IoU depend on how confident the model has to be. The
threshold with the best average F1 is chosen on the validation photos and stored. The test photos are
measured with that same value. The library alone would pick a new best value on the test photos, which
would make the test result look better than it is.

## Results

### Parts model, run `baseline-1`, 100 validation photos

These numbers are for choosing between runs. They are not the final result: the best epoch and the
threshold (0.48) were chosen on the same photos.

| Precision | Recall | F1 | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|
| 0.89 | 0.86 | 0.88 | 0.89 | 0.60 | 0.78 |

| Part | Precision | Recall | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|
| Rocker-panel | 0.87 | 0.90 | 0.90 | 0.49 | 0.54 |
| Roof | 0.88 | 0.82 | 0.84 | 0.39 | 0.64 |
| Grille | 0.72 | 0.75 | 0.81 | 0.57 | 0.65 |
| Back-door | 0.93 | 0.89 | 0.89 | 0.30 | 0.65 |
| Trunk | 0.65 | 0.62 | 0.65 | 0.44 | 0.66 |
| Quarter-panel | 0.91 | 0.74 | 0.83 | 0.51 | 0.70 |
| Front-door | 0.96 | 0.90 | 0.93 | 0.32 | 0.71 |
| License-plate | 0.76 | 0.86 | 0.84 | 0.55 | 0.72 |
| Mirror | 0.91 | 0.91 | 0.93 | 0.44 | 0.73 |
| Back-window | 0.91 | 0.90 | 0.92 | 0.60 | 0.76 |
| Front-bumper | 0.95 | 0.91 | 0.92 | 0.64 | 0.81 |
| Front-window | 0.94 | 0.92 | 0.98 | 0.71 | 0.83 |
| Fender | 0.94 | 0.92 | 0.95 | 0.69 | 0.83 |
| Back-windshield | 0.85 | 0.86 | 0.86 | 0.76 | 0.84 |
| Back-bumper | 0.92 | 0.84 | 0.91 | 0.68 | 0.86 |
| Back-wheel | 0.96 | 0.95 | 0.96 | 0.79 | 0.88 |
| Headlight | 0.95 | 0.83 | 0.91 | 0.68 | 0.89 |
| Front-wheel | 0.94 | 0.97 | 0.98 | 0.83 | 0.89 |
| Tail-light | 0.87 | 0.71 | 0.81 | 0.55 | 0.91 |
| Hood | 0.96 | 0.91 | 0.94 | 0.81 | 0.92 |
| Windshield | 0.98 | 1.00 | 1.00 | 0.89 | 0.93 |

**The door masks leave out the glass.** The labels draw a door together with its window: in 93% of the
training photos with both parts, more than 80% of the front window lies inside the front door. The
library's default setting `overlap_mask` cuts smaller parts out of larger ones during training, so the
model learned the door without the window. With the same cut applied to the validation labels, the IoU of
the front door is 0.91 instead of 0.71, of the back door 0.82 instead of 0.65, of the trunk 0.77 instead of
0.66, and the average 0.81 instead of 0.78. The official numbers above stay as the script wrote them.

For this project the cut is useful, because a pixel of damage then mostly belongs to one part. It also
means that the damaged share of a door is a share of its body without the glass.

**Real weaknesses**, not explained by the glass:

- Rocker panel: IoU 0.54. The model finds it in most photos but misses 39% of its area.
- Quarter panel: not found in 16 of the 81 photos that show it.
- Roof: IoU 0.64, not found in 8 of 75 photos.

First decision: keep this run, and train again only if it causes wrong links between damage and part once
both models run together. The trial below shows that it does.

### Trial of both models together, 24 December 2026

A trial, not a result: the damage model had finished only 28 of 80 epochs. Both models ran through the
application's own code on 100 random VehiDE validation photos, with the damage threshold (0.22) chosen on
the same photos. VehiDE has no part labels, so the links could only be checked by eye.

- 149 damages were found. **75 of them had no part under them**, and 29 photos had no part at all.
- Some links were wrong with a high overlap, for example broken glass linked to a front wheel (78%).
- The reason seen in the pictures: most VehiDE photos are close-ups, while the parts model learned from
  photos of whole cars.

The same effect appears on the parts validation photos themselves. One random point on a labelled body panel
was taken in each of 60 photos, and the photo was cropped more and more tightly around it:

| Crop | Right part | Wrong part | No part |
|---|---|---|---|
| Whole photo | 85% | 5% | 10% |
| 2 times closer | 75% | 7% | 18% |
| 3 times closer | 58% | 15% | 27% |
| 4 times closer | 37% | 20% | 43% |

Decision: train the parts model again with a much stronger scale change (from 0.6 to 1.4 now, 0.5 to 3.0 in
the second run: `--set scale=[0.5,3.0]`), and compare it with this
run on whole photos and on the crops. The matching limits are chosen after that, because stricter limits
cannot repair a part that was not found. Very tight close-ups may stay without a part, since they often do
not show which part it is; the application then says so and does not guess.

### Parts model, second run `closeup-1`, 26 December 2026

Trained on Kaggle (Tesla T4, 100 epochs, 44 minutes) with the same script, data, split and seed. The only setting
changed is `scale=[0.5,3.0]`. The library versions differ slightly (PyTorch 2.11 instead of 2.14 on Colab).

**Whole photos**, the same 100 validation photos, threshold 0.47:

| Run | Precision | Recall | F1 | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|---|
| `baseline-1` | 0.89 | 0.86 | 0.88 | 0.89 | 0.60 | 0.78 |
| `closeup-1` | 0.90 | 0.87 | 0.88 | 0.90 | 0.62 | 0.80 |

These differences are too small to call an improvement. Single parts move both ways: the IoU of the grille
goes from 0.65 to 0.78 and of the quarter panel from 0.70 to 0.81, of the license plate from 0.72 to 0.67.
The rocker panel stays at 0.54.

**Close-ups**, the test described above, now with one point in each of the 100 validation photos (the first
60 are the earlier ones and give the earlier numbers again):

| Crop | Right part, old | Right part, new | Wrong part, old | Wrong part, new | Fixed / broken |
|---|---|---|---|---|---|
| Whole photo | 81% | 85% | 4% | 5% | 7 / 3 |
| 2 times closer | 75% | 81% | 4% | 4% | 8 / 2 |
| 3 times closer | 54% | 81% | 15% | 7% | 28 / 1 |
| 4 times closer | 34% | 71% | 22% | 10% | 40 / 3 |

**Real damage photos**, 100 random VehiDE validation photos with 131 damages found by the damage model
`baseline-1`:

| | Old | New |
|---|---|---|
| Damages with no part under them | 74 | 43 |
| Damages with at least half of their area on one part | 44 | 70 |
| Photos in which no part is found | 38 | 21 |

VehiDE has no part labels, so the last table counts found parts and does not show that they are the right
ones.

Decision: use `closeup-1` in the application. A third of the damages still have no part, so the application
must keep saying so instead of guessing.

### Damage model, run `baseline-1`, 1,361 validation photos

These numbers are for choosing between runs and not the final result: the best epoch and the threshold
(0.30) were chosen on the same photos. Training stopped by itself after 62 of 80 epochs, because the 20
epochs after epoch 42 brought no improvement. It ran in two sessions, continued after epoch 28.

| Precision | Recall | F1 | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|
| 0.58 | 0.40 | 0.46 | 0.41 | 0.22 | 0.44 |

| Damage | Labels | Precision | Recall | F1 | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|---|---|
| Dent | 544 | 0.52 | 0.17 | 0.26 | 0.19 | 0.08 | 0.23 |
| Scratch | 1,492 | 0.46 | 0.25 | 0.33 | 0.25 | 0.10 | 0.40 |
| Tear | 512 | 0.51 | 0.32 | 0.39 | 0.33 | 0.15 | 0.38 |
| Broken lamp | 267 | 0.59 | 0.38 | 0.46 | 0.38 | 0.19 | 0.40 |
| Puncture | 222 | 0.55 | 0.43 | 0.48 | 0.41 | 0.21 | 0.39 |
| Missing part | 266 | 0.69 | 0.53 | 0.60 | 0.56 | 0.36 | 0.57 |
| Shattered glass | 220 | 0.74 | 0.68 | 0.71 | 0.72 | 0.48 | 0.73 |

What this means:

- **The model misses more than it finds.** At this threshold it finds 40% of the labelled damages, averaged
  over the classes, and 58% of what it reports is right. The application must not present "no damage found"
  as "the car has no damage", and a person has to check the result.
- **Dents and scratches are the weakest.** It finds 17% of the dents and 25% of the scratches, and these two
  are 58% of the validation labels.
- Shattered glass and missing parts work best.

**Review of the errors**, 300 random validation photos with 802 labels, at the same threshold. The shares below
count every label once, so scratches weigh more than in the averages above.

| Damage | Labels | Found | Shape differs | Other type | Seen, but not sure enough | Not seen |
|---|---|---|---|---|---|---|
| All | 802 | 30% | 8% | 2% | 19% | 41% |
| Dent | 135 | 16% | 8% | 0% | 16% | 59% |
| Scratch | 353 | 23% | 8% | 0% | 24% | 45% |
| Tear | 111 | 36% | 2% | 7% | 17% | 38% |
| Puncture | 43 | 26% | 5% | 9% | 21% | 40% |
| Broken lamp | 57 | 42% | 16% | 2% | 11% | 30% |
| Missing part | 56 | 55% | 11% | 5% | 20% | 9% |
| Shattered glass | 47 | 68% | 13% | 0% | 9% | 11% |

- **Small damages are lost.** The model finds 12% of the damages that cover less than 0.5% of the photo and
  61% of those that cover more than 8%.
- **It rarely mixes up the types** (2% of the labels). The problem is seeing the damage at all.
- Of its 411 reports, 59% are right, 16% have the right type but another shape, 5% another type, and 20% are
  where no damage is labelled.
- **In 50 of the 300 photos it reports nothing although damage is labelled.**
- In the pictures looked at (12 with missed dents, 12 with missed scratches), many labels are rough: one
  outline around several scratches, or a large area around a soft dent. Some correct findings therefore count
  as errors. Dents without a visible edge are also hard to see for a person.

The photos are stored up to 1024 pixels wide, but the model works at 640, so thin scratches lose detail.
Giving this model larger pictures without new training does not help: on 100 validation photos mAP50 was
0.46 at 640 and 0.44 at 960.

Decision: train a second run with `imgsz=960`, after the second parts run. The batch goes from 16 to 12 so
that it fits in the GPU memory; nothing else changes. It may help small damages, which is not proven. It needs
about twice the computing time, so several sessions of the free GPU. The two runs are compared on the
validation photos.

### Damage model, second run `large-1`, 26 December 2026

Trained on Kaggle (Tesla T4) with the same script, data, split and seed. Changed: `imgsz=960` and `batch=12`.
The PyTorch version differs slightly (2.11 instead of 2.14). It ran in two sessions, continued after epoch 63,
and stopped by itself after 68 of 80 epochs, because the 20 epochs after epoch 48 brought no improvement.

**All 1,361 validation photos**, each run at its own threshold (0.30 and 0.29):

| Run | Precision | Recall | F1 | mAP50 | mAP50-95 | Mask IoU |
|---|---|---|---|---|---|---|
| `baseline-1` | 0.58 | 0.40 | 0.46 | 0.41 | 0.22 | 0.44 |
| `large-1` | 0.57 | 0.42 | 0.48 | 0.42 | 0.23 | 0.45 |

Recall for dents goes from 0.17 to 0.19 and for scratches from 0.25 to 0.26.

**Review of the errors**, the same 300 photos with 802 labels as above. Each model gets its own picture size,
and both are judged on the same grid:

| | `baseline-1` | `large-1` |
|---|---|---|
| Labels found | 30% | 30% |
| Dents found (135) | 16% | 17% |
| Scratches found (353) | 23% | 22% |
| Damages under 0.5% of the photo found (260) | 12% | 14% |
| Damages over 8% of the photo found (172) | 61% | 56% |
| Reports that are right | 59% of 411 | 54% of 445 |
| Photos with labels but no report | 50 | 38 |
| Time per photo on the development computer (CPU) | 0.23 s | 0.44 s |

The new run finds 49 labels that the old one misses and misses 48 that the old one finds. With whole photos
drawn again at random (4,000 times), the 95% range of the difference is -2 to +3 points for the labels found,
-2 to +6 points for the small damages, and -9 to 0 points for the share of right reports.

Decision: keep `baseline-1` in the application. The larger pictures did not solve the problem they were meant
to solve: small damages, dents and scratches are still mostly missed. The slightly higher averages do not
justify about twice the computing time. What limits the model is not proven; the rough labels described above
are one possible reason.

### Linking damage to parts: the two limits, 26 December 2026

No dataset has labels for parts and damages on the same photo. `ml/scripts/calibrate_association.py` therefore
lays real damage outlines (VehiDE, validation) on the labelled parts of the 100 validation photos of Car Parts,
also cropped 2, 3 and 4 times closer: 1,999 damages. The parts are predicted by `closeup-1`. A link is right when
at least half of the damage lies in the labels of the linked part. The limits with the highest (right - wrong)
share are taken; a damage left open counts as zero.

| Rule | Right | Wrong | Left open |
|---|---|---|---|
| Always the strongest part | 73% | 21% | 6% |
| **At least 0.50 of the damage on the part, lead of at least 0.05** | 69% | 7% | 25% |

By crop, whole photo to 4 times closer, the wrong share is 3%, 5%, 6% and 14%. All five groups of photos
choose the same limits when they are left out, so the numbers on unseen photos are the same.

What limits these numbers:

- The 0.50 agrees with the definition of "right", which is part of the reason why it wins. If "right" means the
  part with the largest labelled share, lower limits win unless a wrong link costs three times a right one, and
  0.50 then gives 64% right and 12% wrong. The limit is kept because it is easy to explain: most of the damage
  must lie on the part.
- The lead of 0.05 is the smallest value tried in the script and hardly matters (7% wrong for 0.05 to 0.20).
- The outlines are laid at random, on undamaged cars. Real damage also changes the look of the part.

**Real damage photos**, 100 random VehiDE validation photos with the models and limits of the application:
131 damages, 57 linked (44%), 4 ambiguous, 70 without a part (45 with no part under them, 25 below 0.50).

**Review of the 57 linked pictures by the team** (`ml/reports/association/review.json`): the part name is wrong
in 10 and not clearly wrong in 47 (82%; 95% range about 71 to 90%). This is less good than in the test above.

| No. | Application | Seen in the picture |
|---|---|---|
| 7 | Front door | Mirror |
| 11, 24 | Front bumper | Rear bumper (rear lamp visible) |
| 22 | Front wheel | Loose piece of glass |
| 32 | Front door | Glass of a truck |
| 34 | Front bumper | Rocker panel |
| 37 | Fender | A door (handle visible) |
| 50 | Front bumper | Glass |
| 51 | Fender | Rear door or quarter panel |
| 55 | Front bumper | Fender |

How far this can be trusted: the first pass by a team member named no errors; the 10 were then pointed out by the
AI assistant and confirmed by the team member. It was therefore not an independent review, nobody with repair
experience took part, and some of the 47 pictures are too close to be sure. The 82% count linked damages only: 74 of
the 131 damages have no part.

In 8 of the 10 errors more than 97% of the damage lies on the part, so stricter limits do not remove them; the parts
model names the part wrongly. A person has to check the part.
Policy, for the checklist:

- A damage across two parts goes to the part with most of it, if the limits are met; otherwise it stays open.
  All candidates are stored. It is not split.
- Part masks that overlap are kept as they are. If both cover the damage alike, the result is ambiguous.
- Every damage has one record and at most one part. The damage model reported the same place twice, as two
  types, 3 times in these photos; the share of a part that is damaged counts such pixels once.

### Still open

To be added: the confusion matrix and one evaluation of each final model on the test photos.

## Severity: rating by the team

No expert is available, so at least two team members rate the same 60 damages separately. The rule names are
the categories of the research; the wording below was our proposal for this rating.

| Category | Rule: which repair does the part need? |
|---|---|
| Minor | Only the surface is damaged and the shape is unchanged: polishing or light painting |
| Moderate | The shape changed or the scratch is deep, but the part can be repaired |
| Severe | Broken, torn off, missing or badly bent: the part most likely has to be replaced |

- `ml/scripts/severity_cases.py` ran the active models on 260 random VehiDE validation photos (seed 9) and
  found 184 linked damages. It chose 60 from 60 photos, 7 to 9 per damage type, spread over the measured shares.
  The sample is balanced by type on purpose, so it does not show how often each type occurs.
- The raters see the photo, the damage type and the part. The page does not show the share or the model score.
- Other answers: not visible, wrong part name, no damage. These cases are left out of the limits.
- Six cases appear twice, to see how steady one rater is.

**Result** (`ml/scripts/calibrate_severity.py`, `ml/reports/severity/calibration.json`): **no limits are activated.**
Three people without repair experience rated all cases.

| Pair | Both gave a category | Same category | Weighted kappa |
|---|---|---|---|
| A and B | 32 | 21 | 0.56 |
| A and C | 28 | 19 | 0.73 |
| B and C | 26 | 24 | 0.92 |

- At least two raters agree on a category in 36 of 60 cases: 6 minor, 14 moderate, 16 severe. In 9 cases they
  agree that the part name is wrong, in 2 that there is no damage, in 2 that it is not visible; 11 have no majority.
- One rater gave the same answer to 5, 5 and 4 of the 6 repeated cases.

Each method below was fitted without the case it was tested on:

| Method | Right, of 36 | Balanced accuracy |
|---|---|---|
| Always "severe" | 16 | 0.33 |
| Limits on the damaged share | 19 | 0.58 |
| Damage type alone | 35 | 0.94 |

The share does not separate the categories: small holes and tears were rated higher than larger scratches.
The high value of the damage type must not be presented as a model result. The examples in the rule table name
damage types (broken lamp as severe, dent as moderate), and the raters saw the type, so the rule itself leads to
this answer. Inside one type nearly all cases have the same category, so the sample cannot show whether the share
adds anything there.

Limits of this study: 36 cases, no expert, 6 minor cases, damages and parts found by the models.
### Severity rule in use: category by damage type

The project team chose this rule after the result above (`ml/configs/severity_rule.json`, registered as
`severity_config` 1). The supervisor approved it, as reported by the team on 26 December 2026.

| Damage type | Estimated severity |
|---|---|
| Scratch | Minor, whatever its size |
| Dent, tear, puncture | Moderate |
| Broken glass, broken lamp, missing part | Severe |

- It is a rule, not a trained model, so no accuracy is claimed for it. The website and the report call it an
  estimate that no repair professional has confirmed.
- It needs no part, so a damage without a clear part also gets a category. The damaged share is shown next to it.
- A wrong damage type gives a wrong severity.
- Planned but not active: a large dent, tear or puncture counts as severe. No limit for "large" is known; it needs
  about 30 cases rated by a repair professional.
