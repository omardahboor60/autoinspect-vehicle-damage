# ml/ — Research workspace

Dataset auditing, conversion, training and evaluation (roadmap Phases 5–6). The datasets are audited,
split and converted, and the first two models are trained. No dataset files or models are stored in this repository.

- Data: `docs/DATASET_VALIDATION.md` and `docs/DATA_LICENSES.md`
- Settings, metrics and results: `docs/MODEL_TRAINING.md`
- Training on Colab or Kaggle: `notebooks/train_colab.ipynb`, `notebooks/train_kaggle.ipynb`; upload the files that
  `prepare_datasets.py convert` and `train.py bundle` write to `data/prepared/`

```
ml/
  data/       derived artefacts only (split manifests, converted annotations) — git-ignored
  configs/    versioned training / evaluation configs
  scripts/    dataset audit, conversion, training, evaluation, export scripts
  notebooks/  exploratory notebooks (no results are copied into docs by hand)
  reports/    generated evaluation reports (the only source of metrics shown in the app)
```

## Datasets

The **Car Parts** and **VehiDE** datasets already live elsewhere on this computer. They are
referenced, never copied, moved or modified. Configure their locations with environment
variables (also read by the backend settings, which only record them):

```powershell
$env:AUTOINSPECT_CAR_PARTS_DATASET_DIR = "D:\datasets\car-parts"
$env:AUTOINSPECT_VEHIDE_DATASET_DIR = "D:\datasets\vehide"
```

## Rules carried over from the planning documents

- Metrics are produced by scripts and written to `reports/`. They are never typed by hand.
- Model weights (`*.pt`, `*.onnx`, …) are git-ignored and registered through the backend's
  `model_versions` table with their SHA-256, class map and evaluation report.
- No severity thresholds or repair prices are invented. See `docs/AI_INTEGRATION_PLAN.md`.
