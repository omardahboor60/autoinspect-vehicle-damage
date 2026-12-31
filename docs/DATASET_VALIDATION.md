# Dataset validation

State on 23 December 2026. The numbers come from the generated reports in
`ml/reports/dataset_audit/` and `ml/reports/dataset_split/`; if they differ from this page, the
reports are right.

## Data used

| | Car Parts | VehiDE v2 |
|---|---|---|
| Images in the dataset | 998 | 13,622 |
| Images used | 998 | 13,358 |
| Train / validation / test | 798 / 100 / 100 | 10,636 / 1,361 / 1,361 |
| Classes | 21 vehicle parts | 7 damage types |
| Objects in the dataset | 15,767 | 35,487 |

The two datasets are never mixed. Each has its own split, class list, archive and model.

## Differences from the research report

| Report | Local data | Reason |
|---|---|---|
| Car Parts 798 / 100 / 100, 21 classes | the same | |
| VehiDE 13,945 images | 13,622 | The report describes version 1. Version 2 removed thumbnails, duplicates and one corrupt photo. |
| VehiDE split 11,156 / 1,394 / 1,395 | 10,636 / 1,361 / 1,361 | Fewer photos, and 264 were left out (below) |
| 8 VehiDE categories with "non-damage" | 7 damage classes | Version 2 has no "non-damage" class and no photo without damage |

## Images left out

The original files are untouched. The lists are in `ml/configs/splits/<dataset>_exclusions.csv`.

| Reason (VehiDE) | Photos |
|---|---|
| Vehicle unknown and taken within 10 minutes of a validation or test photo | 252 |
| JPEG with missing picture data (grey area) | 11 |
| No usable annotation left | 1 |

No Car Parts image was left out. Polygons with fewer than 3 points or at most 16 square pixels are
dropped: 1 in Car Parts, 128 in VehiDE (mostly specks belonging to a larger object).

## Why the supplied VehiDE split is not used

The publisher's split has the same cars on both sides: 1,068 vehicles are in train and in
validation, and 1,729 of the 2,024 validation photos with a readable caption (85%) show a car that
is also in train. Scores measured on it would be too high.

The new split keeps every vehicle on one side:

1. Photos are grouped by the number plate line of the burned-in caption, compared as an image, over
   all dates. Near-duplicate photos are put in the same group.
2. Whole groups are given to train, validation or test (seed 20261223) so that image counts and all
   class counts approach 80/10/10.
3. Photos without a readable plate are used only for training, because their car is unknown. If such
   a photo was taken within 10 minutes of a validation or test photo it is left out.

| Leakage check | Car Parts | VehiDE |
|---|---|---|
| Groups in several splits | 0 | 0 |
| Identical files in several splits | 0 | 0 |
| Near-duplicate pairs across splits | 0 | 0 |
| Vehicles from the separate audit in several splits | n/a | 0 |

## Conversion

Images are reduced to at most 1,024 px (never enlarged) and saved as JPEG, with YOLO segmentation
labels. The caption area of every VehiDE photo is painted grey, for privacy and so the model cannot
learn from the text. Letterboxing and augmentation are done by the training library; augmentation is
applied to train only.

`prepare_datasets.py check` compares the converted archive with the original annotations: file list,
number of labels, class of every label, coordinates in range, and the mask overlap on a sample. The
results are in `ml/reports/dataset_split/<dataset>_conversion_check.json`.

## Known limits

- **Labels are not all correct.** In a small Car Parts sample a front wheel was labelled
  `Back-wheel`. Scripts cannot measure this; people have to review samples.
- **Car Parts may show one car in several photos.** The photos carry no vehicle identity, so only
  identical and very similar images could be checked.
- **1,356 training photos in VehiDE have no known vehicle.** Those without a capture time (from
  other sources) could still show a car that is in test. The chance is small but not zero.
- **No undamaged photos.** False alarms on undamaged cars cannot be measured with VehiDE. A separate
  set of undamaged photos is needed for that test.
- **Class imbalance.** About 40% of the VehiDE objects are scratches. Report results per class.
- **Plates on the cars are visible.** Check example images before publishing them.

## Reproduce

```powershell
backend\.venv\Scripts\python.exe ml\scripts\audit_datasets.py vehide --archive <vehide.zip>
backend\.venv\Scripts\python.exe ml\scripts\prepare_datasets.py split
backend\.venv\Scripts\python.exe ml\scripts\prepare_datasets.py convert vehide --archive <vehide.zip>
backend\.venv\Scripts\python.exe ml\scripts\prepare_datasets.py check vehide
backend\.venv\Scripts\python.exe -m pytest ml\tests
```
