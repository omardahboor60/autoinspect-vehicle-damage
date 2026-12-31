# AutoInspect AI — AI Integration Plan

> **Document status:** Stages 1 to 4 and the worker are implemented in `backend/app/pipeline/` and `backend/app/worker.py` and tested with stand-in models. The first trained models ran in the website on 25 December 2026 (`TEST_RESULTS.md`), no limits are chosen, and stage 5 (cost) is not implemented.
> This document defines **contracts and rules** that hold for whichever models Phase 6 selects. Every threshold or parameter marked **[X]** has no value yet, and none may be invented.
> Tags: **[R]** research report, **[E]** engineering recommendation, **[X]** open decision (IDs U1–U20 refer to `PROJECT_UNDERSTANDING.md` §10).

## 1. Pipeline Contract Overview

```
InspectionImage (canonical RGB, H×W)
   ├─► PartSegmenter.predict(image)   → list[PartInstance]      (Stage 1)  [R]
   ├─► DamageSegmenter.predict(image) → list[DamageInstance]    (Stage 2)  [R]
   └─► Associator.associate(damages, parts) → list[Association] (Stage 3)  [R]
          └─► SeverityAssessor.assess(association) → SeverityResult        (Stage 4)  [R]
                 └─► CostEstimator.estimate(features) → CostResult         (Stage 5)  [R]
ImageAnalysisResult = all of the above + metadata → persisted → report (Stage 6)
```

- Stages 1 and 2 are independent and can run in parallel on the same image. Stages 3–5 are deterministic or lightweight and run on CPU. **[E]**
- Each stage is a typed Python interface (`Protocol`). Concrete *adapters* wrap the framework chosen in Phase 6, so the worker, database and API do not change when the model changes. **[E]**

## 2. Model Input and Output Requirements

### 2.1 Input [E]

- **Canonical image:** the sanitized stored image. EXIF orientation is already applied, metadata is stripped, it is decoded as **RGB uint8, H×W×3**, and it is kept at **original resolution**. Its SHA-256 is recorded.
- **Preprocessing** (resize, letterbox, normalization) happens **inside the adapter** using the `preprocessing` spec exported with the model from training. Inference must use exactly the same transforms as validation and test. Training augmentation is never applied at inference **[R]**.
- **Optional quality gate (U20) [X]:** checks such as minimum resolution, blur or exposure. If one is adopted, its outcome is recorded and a rejected image produces an explicit status, not an empty result.

### 2.2 Output contracts (Pydantic, `inference/autoinspect_inference/contracts.py`) [E]

```python
class Mask(BaseModel):
    encoding: Literal["coco_rle"]
    size: tuple[int, int]          # (H, W) of the canonical image
    counts: str                    # compressed RLE

class Instance(BaseModel):
    class_index: int
    class_label: str               # resolved via the model's class_map
    confidence: float              # model score in [0,1]; NOT a calibrated probability unless validated
    mask: Mask
    bbox_xywh: tuple[int, int, int, int]
    area_px: int                   # computed from the decoded mask, not from the bbox

class PartInstance(Instance): ...
class DamageInstance(Instance): ...

class Association(BaseModel):
    damage_ref: int                # index into damages
    status: Literal["assigned", "ambiguous", "unassigned"]
    part_ref: int | None
    intersection_px: int | None
    damage_coverage: float | None  # |D∩P| / |D|
    candidates: list[Candidate]
    reason: str | None

class SeverityResult(BaseModel):
    status: Literal["assessed", "uncalibrated", "not_assessable"]
    damage_ratio: float | None     # |D∩P| / |P|
    severity: Literal["minor", "moderate", "severe"] | None
    reason: str | None

class CostResult(BaseModel):
    status: Literal["estimated", "model_unavailable", "not_estimable"]
    features: dict | None
    currency: str | None
    point_estimate: Decimal | None
    interval: tuple[Decimal, Decimal] | None
    reason: str | None
```

Requirements every adapter must meet:

- Masks are returned **at canonical image resolution**, in the image's pixel frame.
- Labels come from the model's own `class_map`, never from hard-coded lists.
- Empty predictions are a valid result (a list of length 0). They are distinct from a failure, which raises.

## 3. Model Loading Strategy [E]

1. At worker start-up, query `model_versions` for the `active` version of each task.
2. For each version:
   - Download the artifact.
   - **Verify its SHA-256** against the registry.
   - Load the class map and the preprocessing spec.
   - Select the device (CUDA if available, otherwise CPU, configurable).
   - Put the model in eval mode with gradients disabled.
   - **Warm up** on a blank tensor.
3. **Fail closed.** On a hash mismatch, load error or class-map mismatch, the stage is marked unavailable and the worker logs the cause. Runs record that stage as `model_unavailable`. A stale or alternative model is never silently used.
4. Models stay resident in the worker process. Hot reload happens only when an activation change is detected, by polling the registry or restarting the worker. Each run pins the version IDs it used, so a version swap in the middle of a run cannot mix versions.
5. Framework-specific export formats (native PyTorch weights, TorchScript, ONNX) are chosen in Phase 6 **[X]**. The adapter interface hides this choice.

## 4. Segmentation Mask Representation [E]

| Where | Representation | Why |
|---|---|---|
| In memory (worker) | Boolean NumPy array H×W | Exact set operations for association and ratios |
| Persisted (DB) | COCO **RLE** (compressed `counts`) + `size` in `jsonb` | Compact, lossless, standard (pycocotools), language-agnostic |
| API → frontend | The same RLE, decoded in the browser to an `ImageData` alpha mask; or a **simplified polygon** derived server-side for lightweight display | No server-rendered overlays needed; the viewer toggles classes |
| Report/PDF | Overlay drawn from the RLE when the PDF is downloaded | Static document |

- **Area** is always the count of mask pixels at canonical resolution. All ratios are computed in the **same pixel frame**. **[R]** (Pixel-count definition of area.)
- If the model predicts masks at a lower resolution, the adapter upsamples them to canonical resolution *before* any measurement, and the upsampling method is recorded in `preprocessing`.
- Polygons are for display only. Measurements never use simplified polygons.

## 5. Associating Results with Individual Images [E]

- Every inference result belongs to exactly one `image_analysis`, which is one image within one inference run. Every instance row carries that foreign key.
- Associations may only link damages and parts from the **same** image analysis. This is enforced in code and tested.
- `image_analysis.image_sha256` records the exact pixels that were analysed.
- **Multi-image inspections:**
  - Each image is analysed independently. This matches the per-image methodology in the report **[R]**.
  - **Cross-image fusion or deduplication of the same physical damage is not performed** until U17 is decided. Methods for it exist in the literature, for example Ma et al. 2024.
  - Consequence: the report presents findings **per image**. No inspection-level "total repair cost" is computed by summing images, because the same damage photographed twice would be counted twice. A total is shown only after an aggregation rule has been decided and documented.

## 6. Damage-to-Part Mapping [R] with [X] parameters

The algorithm skeleton follows the report: "overlap between damage mask and part masks … strongest valid spatial association … uncertain cases treated separately". Parameter values are **[X]** (U6–U8).

```
for each damage D:
    candidates = []
    for each part P (same image):
        I = |D ∩ P|
        if I > 0:
            candidates.append(P, I, coverage = I / |D|)
    sort candidates by coverage, descending
    if no candidates                      → UNASSIGNED (reason: no_overlap)
    elif best.coverage < τ_min            → UNASSIGNED (reason: below_min_overlap)          τ_min  [X]
    elif second exists and best.coverage - second.coverage < δ_margin
                                          → AMBIGUOUS  (reason: margin_too_small)           δ_margin [X]
    else                                  → ASSIGNED to best
    store all candidates (for multi-part analysis and error analysis)
```

Implemented in `backend/app/pipeline/association.py` (this section) and `severity.py` (section 7). Both limits and all severity limits are required settings without defaults. The association limits are chosen (0.50 and 0.05, `MODEL_TRAINING.md`); the severity limits are not. Overlapping part masks give similar coverages and therefore end as AMBIGUOUS.

Engineering notes **[E]**:

- **The overlap measure is "share of the damage that falls inside the part" (`|D∩P|/|D|`)** rather than IoU. A small damage on a large part has a tiny IoU, even when it lies entirely inside the part. This is a proposal to confirm experimentally (U6).
- **Overlapping part masks.** Instance segmentation can produce overlapping part masks. Options include resolving overlaps by confidence into a non-overlapping label map, or keeping the raw masks. This is decided together with U2. Whatever is chosen is recorded in `association_config`.
- **Damage spanning several parts (U7).** The candidate list keeps every per-part intersection, so a future "split per part" policy can be applied without re-running the models.
- **Part-class filtering.** For example, whether damage on a "wheel" or "window" part class is meaningful for some damage types is part of the taxonomy alignment (U18). It is never hard-coded silently.
- Association parameters are stored as a versioned `association_config` in the registry and referenced by each run.

## 7. Severity Measurement [R]

```
damage_ratio = |D ∩ P| / |P|        where P = the associated part's predicted mask (visible pixels)
```

- **Update, 26 December 2026:** the active `severity_config` gives a category by damage type (`MODEL_TRAINING.md`). It also applies to damages without a part, which then have no ratio. The points below describe the ratio and the limits on it, which stay supported.
- The ratio is computed **only when the association status is `assigned`**. Otherwise the status is `not_assessable` with the reason inherited from the association.
- If `|P| = 0` (a degenerate mask), the status is `not_assessable` with the reason `degenerate_part_mask`.
- **Category mapping:**
  - The report says the ratio "together with relevant information such as damage type" maps to Minor, Moderate or Severe, with thresholds **calibrated and validated on manually reviewed reference cases** **[R]**.
  - The thresholds, and whether they differ by damage type, are **[X] (U9)**.
  - Until a `severity_config` version with calibrated thresholds is **active**, every assessment is stored as `status = uncalibrated`, with `damage_ratio` set and `severity = NULL`.
  - The UI and report show the ratio and the label "Severity not calibrated".
  - **No provisional thresholds are shipped.**
- **Calibration procedure (proposal for U9–U11) [E]:**
  - Reviewers label a reference set using a written guide.
  - Inter-rater agreement is measured and reported.
  - Thresholds are fitted on a calibration subset only.
  - Performance is reported on a held-out subset with the metric chosen for U11.
  - The resulting config records its calibration-report URI and dataset hash.
- **Multiple damages on one part (U8) [X]:** per-instance ratios are stored, and the per-part union policy, if adopted, is applied at reporting time from the stored masks.
- **Known measurement caveats** (stated in the report and the UI):
  - The ratio uses the *visible, projected* part area. It changes with viewpoint, occlusion, truncation at the image border and segmentation error.
  - It is a heuristic indicator, consistent with the literature (Li et al., 2026) **[R]**.

## 8. Cost Prediction from Structured Features [R] with [E]/[X] details

### 8.1 Feature schema (versioned with the cost model) [E]

| Feature | Source at inference | Status |
|---|---|---|
| `part_label` | Stage 3 (assigned part) | **[R]** |
| `damage_type` | Stage 2 class label | **[R]** |
| `severity` | Stage 4 category | **[R]**. Requires calibrated severity |
| `damage_ratio` | Stage 4 | **[E]** Candidate extra feature. Include it only if the cost dataset records it **[X]** |
| `repair_action` | **Undefined at inference** | **[R]** "where available". Its source is **[X] (U13)**: user-provided, rule-derived, a separate classifier, or dropped |
| Vehicle context (make, model, year, segment) | User input | **[X] (U12)**. Not in the report's cost record |
| Pricing context (market, currency, price date) | System config | **[E]**. Required to interpret the output |

### 8.2 Rules

- **Vocabulary alignment (U18).** Categorical feature values must come from the same vocabularies the cost model was trained on. A mapping table (model class label → cost-dataset category) is versioned with the cost model. Unmapped values give `not_estimable` with the reason `category_not_in_training_vocabulary`. They are never coerced to the nearest category.
- **Preconditions.** A cost is estimated only when the association is `assigned`, severity is `assessed`, and the required features are present. Otherwise the status is `not_estimable` with a reason, or `model_unavailable` if no active cost model exists.
- **Model.** Regression. XGBoost is the **candidate**, compared against simple baselines in Phase 6. Evaluation uses MAE, RMSE and R² **[R]**. The H3 ablation, with versus without severity, is required **[R]**.
- **Output.**
  - A point estimate in the configured currency, labelled as a **preliminary estimate, not a quotation** **[R]**.
  - An interval only if an uncertainty method has been validated (for example quantile models or conformal prediction) **[X] (U14)**.
  - The exact `features` dictionary is persisted with every estimate.
- **No price lookups or defaults.** If no trained cost model is active, no number is shown.

## 9. Failures and Uncertainty [E]

| Situation | Handling |
|---|---|
| Model for a stage not active or failed to load | Stage status `model_unavailable`. Downstream stages are not computed. The run is `partially_completed` or `failed`. The UI says why |
| Image cannot be decoded or processed | `image_analysis.status = failed` with an `error_code`. Other images continue |
| Zero detections | Valid result: "No damage detected by model *vX*". Shown with the confidence threshold used and the scope caveat. **Not** reported as "vehicle undamaged" |
| Low-confidence instances | Filtered by a **versioned** score threshold chosen on validation data **[X]**. The threshold is stored in `run_config`. Optionally, show suppressed low-confidence detections separately as "low confidence" **[E]** |
| Ambiguous or unassigned association | Stored explicitly. No severity and no cost. Listed in the report under "Damage not linked to a part" |
| Severity uncalibrated | Ratio shown. Category withheld |
| Cost not estimable | Reason shown. No number |
| Transient errors (OOM, I/O) | Bounded retry of the image or run. The attempt count is recorded |
| Worker crash | Heartbeat timeout resets the run to `queued` (bounded) or marks it `failed` |
| Out-of-distribution input (not a car, interior shot) | Not detected unless a quality or OOD gate is adopted (U20) **[X]**. This is a documented limitation |

Confidence scores are **model scores**, not calibrated probabilities. They are labelled "model confidence" and never presented as "accuracy" or "probability of damage" unless a calibration study supports it.

**Prohibited fallbacks:** fabricated or random predictions, hard-coded demo outputs attached to real uploads, default severities or prices, and LLM-generated findings that substitute for model output. If an LLM narrative is ever adopted (U19), its input is restricted to the persisted structured results. Its output must be labelled as generated text, must be checked so that it introduces no entities, numbers or findings absent from the input, and must be stored alongside the structured data it summarizes.

## 10. Inference Metadata and Model Versions [E]

Recorded for **every run**, in `inference_runs` and `image_analyses`:

- The model version IDs for part, damage, association config, severity config and cost. Through the registry, these resolve to artifact hashes, class maps, preprocessing specs, training-data manifest hashes, training-run IDs and evaluation-report URIs.
- `pipeline_code_version` (git commit or package version of `inference/`).
- `runtime_env`: Python, PyTorch, CUDA and framework versions, and the device.
- `run_config`: score thresholds and any runtime options actually used.
- The image SHA-256 at analysis time, and per-stage timings.
- Attempt count, timestamps, and sanitized error codes and details.

Registry rules:

- Registering a model **requires** a generated evaluation report. The `metrics` field is parsed from that report by script.
- At most one `active` version per task.
- Activation and retirement are admin actions and are timestamped.
- Retired versions are kept so that historical runs remain traceable and reports remain reproducible.

Still open: a photo that fails is not repeated, activation needs access to the server's command line, and the check below needs trained models.

Reproducibility check (Phase 7 acceptance): for the test images, the worker's outputs match the offline evaluation pipeline for the same model version within numerical tolerance. This parity ensures that application results correspond to the results reported in the thesis.
