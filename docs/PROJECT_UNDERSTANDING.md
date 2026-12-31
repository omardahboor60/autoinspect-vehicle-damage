# AutoInspect AI — Project Understanding

> **Document status:** Step 0 planning document. Nothing described here has been implemented.
> **Primary source of truth:** `docs/AutoInspect_AI_Research.docx`. The text was extracted and read in full. It contains the front matter, the Abstract, Chapters 1–3 and the References. Chapters 4–7 are listed in "Report Organization" but are **not present** in the document yet.

## Legend

Every statement in the planning documents is tagged by where it comes from:

| Tag | Meaning |
|---|---|
| **[R]** | Explicitly stated in the research report (section named where useful). |
| **[E]** | Engineering recommendation made for this plan. Not a research requirement. It can be changed. |
| **[X]** | Open research decision. It must be settled by experiment, calibration, data collection or a supervisor decision. It must not be filled with invented values. |

---

## 1. Project Summary

**AutoInspect AI** (academic title: *Intelligent Vehicle Damage Detection, Assessment, and Repair Cost Estimation System*) is a BSc graduation project in Data Science / Artificial Intelligence at Middle East University (MEU), Faculty of Information Technology, Jordan.

- **Team:** two students, including Omar Mohammed Dahboor
- **Supervisor:** Dr. Duaa Mehiar

The project proposes a multi-stage AI pipeline that turns photographs of a vehicle into a structured, preliminary assessment of **visible exterior damage**. The assessment covers which part is affected, what type of damage is present, where it is, how severe it is, and an approximate repair cost. **[R, Ch.1]**

The system is a **decision-support tool for preliminary assessment**. It does not replace professional inspectors, repair technicians or insurance assessors. **[R, Ch.1 Scope; Ch.3 Ethics]**

## 2. Research Problem

Manual vehicle damage assessment is time-consuming, subjective and dependent on the evaluator. **[R, Ch.1]** Automating it is hard for several reasons:

- Damage varies widely in size, shape, location and appearance.
- Lighting, reflections, shadows, camera angle, background and image quality make it hard to tell damage apart from a normal surface. **[R]**
- Detection alone is not enough. Severity depends on the extent of the damage *relative to the affected component*. Cost depends on the part, the damage, the severity, the repair action, labour and parts prices. **[R]**

**Problem statement [R]:** develop a reliable AI-based mechanism that turns vehicle images into a structured, practically meaningful damage assessment. It must consistently link *what* is damaged, *where*, *how severely* and *at what expected cost*.

**Research gap [R, Ch.1 & Ch.2]:** prior work covers the stages separately or only partly:

- Wang et al. 2023 (CarDD): detection and segmentation.
- Ma et al. 2024: parts, damage and severity, but no cost.
- Li et al. 2026: part-aware area-ratio severity, but no cost; the severity is a heuristic.
- Ouf et al. 2026: YOLO detection with XGBoost cost, but no explicit part segmentation or severity.

AutoInspect AI proposes to connect **part identification → damage localization and classification → severity → context-dependent cost** in a single interpretable framework.

## 3. Objectives, Research Questions and Hypotheses

### 3.1 Objectives [R, Ch.1]

**Primary objective:** design and evaluate an integrated AI framework that turns vehicle images into a structured damage assessment linking component, damage type and location, severity, and estimated repair cost.

Specific objectives:

1. Build a computer-vision mechanism that identifies vehicle components and detects visible damage.
2. Investigate deep-learning techniques for localizing and classifying damage types.
3. Estimate severity from visual damage characteristics and information about the affected component.
4. Build an ML-based repair-cost estimator from structured assessment outputs (part, damage characteristics, severity).
5. Integrate the stages into a coherent multi-stage pipeline.
6. Evaluate each stage, and the whole framework, with appropriate metrics.
7. Analyse strengths, limitations and practical applicability as an *initial* assessment tool.

### 3.2 Research questions [R]

- **RQ1:** How well can CV and DL identify components and detect and classify visible damage?
- **RQ2:** How far can part and damage information support severity estimation?
- **RQ3:** How far can structured assessment information support repair-cost estimation?
- **RQ4:** How can the stages be integrated coherently?
- **RQ5:** How does performance at each stage affect end-to-end reliability?
- **RQ6:** What are the limitations under real-world image conditions?

### 3.3 Hypotheses [R]

- **H1:** CV and DL can identify components and detect and classify damage with *measurable* performance.
- **H2:** Adding part and damage-characteristic information improves severity estimation compared with "limited damage information alone".
- **H3:** Adding severity together with part and damage type improves cost estimation compared with models without severity.
- **H4:** A multi-stage framework yields a more comprehensive assessment than isolated damage detection.
- **H5:** Upstream errors propagate to downstream tasks, especially severity and cost.

> H2 and H3 are **comparative**. Testing them requires baselines or ablations that the report has not yet defined. See §10.

## 4. System Scope

### In scope [R, Ch.1 Scope]

- Image-based assessment of **externally visible** body damage (dents, scratches, cracks, broken glass and lights, missing or torn parts, and similar) where there is enough visual evidence.
- Part identification, damage localization and classification, severity estimation and repair-cost estimation.
- A structured inspection report.

### Out of scope [R]

- Hidden mechanical, electrical or internal structural damage (engine, transmission, ECUs, suspension, other non-visible systems).
- Safety or roadworthiness inspection and structural certification.
- Accident reconstruction and liability determination.
- Insurance-claim approval and fraud detection.
- Vehicle valuation.
- Repair scheduling and automatic parts ordering.

### Interpretation constraints [R]

- Repair cost is an **AI-supported estimate, not a quotation**. It varies with location, labour, parts prices, vehicle specification, workshop policy and repair method.
- Performance is valid only within the studied damage categories and conditions. Lighting, reflections, angle, occlusion, resolution, vehicle design and damage appearance can all degrade it.

## 5. Expected Inputs

| Input | Source | Notes |
|---|---|---|
| One or more photographs of a passenger vehicle | User upload | **[R]** "vehicle images". Multi-image upload is a product requirement. The report's methodology describes per-image processing and does not define how to combine results across images (see §10). |
| Vehicle context (for example make, model, year) | Optional user input | **[E]** The literature review lists vehicle characteristics as cost factors, but the report's cost-dataset record **does not include them** **[R, Ch.3]**. Whether they become cost features is **[X]**. |
| Expected repair action | Cost dataset field | **[R]** It is used "where available". No model in the report predicts it, so at inference time its source is undefined **[X]**. |
| Pricing context (market, currency, date) | System configuration | **[E]** The abstract mentions "locally collected repair-price information". The currency and market (presumably Jordan) are not stated **[X]**. |

## 6. Expected Outputs

For every uploaded image, and for every detected damage instance:

1. **Vehicle-part segments:** part class, mask and confidence. **[R]**
2. **Damage instances:** damage class, instance mask and confidence. **[R]**
3. **Damage-to-part association:** the affected part, or an explicit *unassigned / uncertain* status. Associations are never forced. **[R]**
4. **Damage ratio:** `Area(D ∩ P) / Area(P)`. **[R]**
5. **Severity category:** Minor, Moderate or Severe, *only after thresholds are calibrated*. **[R]** Until then the category is withheld and shown as "not calibrated". **[E]**
6. **Repair-cost estimate:** a preliminary regression output from a trained model, with currency and model version. **[R]** It is absent if no validated model exists. **[E]**
7. **Structured inspection report:** HTML view and PDF export. **[R] (report), [E] (formats)**

**Report generation and LLMs.** The **Abstract** says "a large language model generates a comprehensive and understandable vehicle inspection report". **Chapter 3 (Methodology) does not mention an LLM anywhere.** This plan treats the report as **deterministic and template-based** **[E]**. Any LLM narrative is an open decision **[X]**. If it is adopted, it may only rephrase validated structured outputs and must never add, infer or "fill in" findings.

## 7. AI Pipeline

```
Vehicle images
  └─► Stage 1  Vehicle-part segmentation              (model A, trained on Car Parts dataset)
  └─► Stage 2  Damage detection & segmentation        (model B, trained on VehiDE)
        └─► Stage 3  Damage-to-part association       (deterministic spatial post-processing)
              └─► Stage 4  Severity estimation        (damage ratio + calibrated thresholds)
                    └─► Stage 5  Repair-cost estimation (regression, XGBoost candidate)
                          └─► Stage 6  Structured inspection report
```

Stages 1 and 2 are independent models trained on independent datasets. They both run on the same image at inference time. **[R, Ch.3]**

### Stage 1: Vehicle-part segmentation [R]

- Input: a vehicle image. Output: segmentation masks and class labels for visible exterior parts.
- Segmentation is used instead of classification because part boundaries are needed for association.
- Evaluation: IoU, precision, recall, F1 and mAP, "as appropriate to the selected implementation".
- Instance versus semantic segmentation is still open: the report says "instance or semantic" **[X]**.
- The architecture is not chosen; the report refers to "the selected segmentation framework" **[X]**. YOLO-family segmentation models appear in the reviewed literature, but none has been selected.

### Stage 2: Damage detection and segmentation [R]

- **Instance** segmentation (explicitly chosen because damage boundaries are irregular). It predicts the location, category and mask of each damage instance.
- Evaluation: precision, recall, F1, IoU and mAP, with class-level analysis.
- The architecture is not chosen **[X]**.

### Stage 3: Damage-to-part association [R]

- For each damage instance, compute the overlap between its mask and every part mask.
- Assign the part with the "strongest valid spatial association".
- Cases where no reliable association exists are **handled separately rather than forced**.
- The overlap metric, the validity threshold, the tie or margin rule, and the handling of damage spanning several parts are **not defined** **[X]**.

### Stage 4: Severity estimation [R]

- `Damage Ratio = Area(Damage ∩ Part) / Area(Part)`, where areas are pixel counts and the part is the associated part mask.
- The ratio, "together with relevant information such as damage type", maps to **Minor / Moderate / Severe**.
- **Thresholds are calibrated and validated on manually reviewed reference cases. They are not chosen arbitrarily.** No threshold values exist yet **[X]**.
- No public image dataset is used for severity. It is derived from the segmentation outputs. **[R]**
- The literature itself treats area-ratio severity as a heuristic indicator, not a validated actuarial measure (Li et al., 2026). **[R, Ch.2]**

### Stage 5: Repair-cost estimation [R]

- Regression on structured inputs: affected part, damage type, severity, and expected repair action where available.
- It is trained on a **custom structured repair-cost dataset** that has not been collected yet. Its size and composition are to be documented after collection.
- Evaluation: MAE, RMSE and R².
- XGBoost is named in the literature (Ouf et al., 2026) and in the project brief as a **candidate**. Chapter 3 only says "regression" **[X]**.

### Stage 6: Inspection report [R / E]

- A structured, understandable report. The format, sections and PDF export are engineering decisions **[E]**.
- The report shows only validated outputs. It never shows invented results.

### Evaluation design [R, Ch.3]

- Each component is evaluated independently, then the pipeline is evaluated end to end on unseen test images **without replacing intermediate predictions with ground truth**.
- Failure-case analysis covers missed damage, misclassification, boundary errors, wrong part association, and errors propagated into severity and cost.

## 8. Datasets and Intended Use

> The figures below come from the **report** **[R]**. They are the research baseline, **not** the result of an audit. No dataset files are present in the repository, and no format, directory layout, class index or label mapping has been verified.

| Dataset | Reported size | Annotation (reported) | Used for |
|---|---|---|---|
| **A. Car Parts and Car Damages, Humans in the Loop: vehicle-parts subset only** | 998 images, 21 exterior part classes | Polygon segmentation | Stage 1 |
| **B. VehiDE** (Huynh et al., 2023) | 13,945 images, >32,000 damage instances, 8 categories (dent, scratch, broken glass, lost parts, puncture, torn, broken lights, non-damage) | Localized damage annotations, with masks per Fig. 3 | Stage 2 |
| **C. Custom repair-cost dataset** | Not yet collected | Records: part, damage type, severity, expected repair action, estimated repair cost | Stage 5 |

Further reported details:

- **No merging.** The two image datasets serve different tasks and stay separate during training. **[R]**
- **Split: 80/10/10** train/val/test, class-balanced "where possible". **[R]**
  - Car Parts: 798 / 100 / 100.
  - VehiDE: 11,156 / 1,394 / 1,395.
  - Total: 14,943 images.
  - The arithmetic in Table 2 checks out.
- **Quality checks [R]:** corrupted images, invalid or inconsistent annotations, and duplicates or near-duplicates are checked to prevent leakage.
- **Preprocessing [R]:** convert annotations to the framework's format, resize, and augment the training set only (flip, scale, translate, controlled transforms).
- The Car Parts dataset has a separate **damage** subset that the report deliberately does **not** use.
- **Ethics [R]:** public datasets are used under their licences for academic purposes only. Identifiable information is excluded or anonymized. Cost contributors take part voluntarily, and their personal identifiers are not stored.

## 9. Research Limitations

From the report **[R]**, with engineering observations **[E]** where marked:

1. **Visual-only evidence.** Hidden damage is out of scope by design.
2. **Image conditions.** Lighting, reflections, viewpoint, occlusion and resolution affect performance.
3. **Dataset availability and generalization.** There are only 998 part images. Domain shift between the Car Parts and VehiDE image distributions, which come from different sources, may degrade association at inference time **[E]**.
4. **Heuristic severity.** The area ratio depends on segmentation quality and on the *visible, perspective-projected* part area. The same dent can produce different ratios from different viewpoints, and a partly visible part inflates the ratio **[E]**.
5. **Context-dependent cost.** Prices vary by market, workshop, labour rate and over time. There is no public image-to-cost dataset, and the custom dataset limits how far results generalize.
6. **Error propagation.** Stage errors compound (H5).
7. **Preliminary nature.** These are decision-support outputs only.

## 10. Unresolved Scientific Decisions

These must be settled by experiment, data collection or a supervisor decision. None may be filled with placeholder values that are then presented as results. **[X]**

| # | Decision | Why it matters | Report status |
|---|---|---|---|
| U1 | **Segmentation architectures** for parts and damage | Determines mask quality, speed and the export format | "Selected framework" not named |
| U2 | **Instance vs semantic** segmentation for parts | Affects overlapping masks and the association logic | "instance or semantic" |
| U3 | **Actual dataset formats, class lists and label maps** | Everything downstream depends on them | Not audited |
| U4 | **VehiDE "non-damage" class:** train it, drop it, or use it as a negative class | Changes the damage taxonomy and metrics | Listed among 8 categories |
| U5 | **Use of the official VehiDE split vs re-splitting 80/10/10** | Comparability with published results versus the stated protocol | 80/10/10 stated |
| U6 | **Association metric and thresholds** (for example the share of the damage mask inside the part, the minimum overlap, and the ambiguity margin) | Defines when a damage is "unassigned" | "strongest valid association", not defined |
| U7 | **Damage spanning multiple parts:** one primary part, or split per part | Changes the ratio, severity and cost | Not addressed |
| U8 | **Several damages on one part:** per-instance ratio or union | Changes the severity semantics | Not addressed |
| U9 | **Severity thresholds and whether damage type changes them** | Core of Stage 4 | "calibrated on manually reviewed reference cases" |
| U10 | **Severity reference set:** who reviews it, how many cases, from which images, and inter-rater agreement | Validity of the calibration | Not defined |
| U11 | **Severity evaluation metric** (for example accuracy, macro-F1 or weighted κ against the reference cases) | Needed to report Stage 4 | Not specified |
| U12 | **Cost dataset:** source (workshops, price lists), market, currency, date, size, vehicle context, labelling protocol | Stage 5 cannot exist without it | "Developed"; composition TBD |
| U13 | **Source of "expected repair action" at inference time** | It is a cost feature, but no stage predicts it | "where available" |
| U14 | **Cost model choice** (XGBoost vs alternatives) and uncertainty reporting | Stage 5 | "Regression"; XGBoost a candidate |
| U15 | **Baselines for H2 and H3** | Comparative hypotheses cannot be tested otherwise | Not defined |
| U16 | **End-to-end ground truth.** VehiDE images have no part annotations and Car Parts images have no damage annotations used, so which images have *joint* part, damage, severity and cost ground truth? | Required for RQ5/H5 and the end-to-end evaluation | Not addressed. **This is the most significant methodological gap.** |
| U17 | **Combining results across images** of the same vehicle, including deduplicating the same damage seen in several photos | Avoids double-counted costs in multi-image inspections | Not addressed (Ma et al. 2024 do multi-view fusion) |
| U18 | **Taxonomy alignment** between the 21 part classes, the 8 damage classes and the cost-dataset vocabulary | Cost features must match model outputs | Not addressed |
| U19 | **LLM-generated report** (Abstract) vs a methodology with no LLM (Ch.3) | Scope consistency and the risk of hallucinated content | Inconsistent |
| U20 | **Input quality gate:** whether to reject blurry, dark or non-vehicle images | Avoids meaningless outputs | Not addressed |

## 11. Editorial Observations on the Report (non-blocking)

These are noted for the team. They do not change the methodology.

- The title page reads "Data since /Artificial Intelligence", which is probably a typo for "Data Science". The supervisor approval block still contains the placeholder "[Program Name]" and is duplicated.
- Chapter 1 cites "Nackathaya et al. (2024)", but the reference list gives the first author of that paper as **Aithal**, S. K. (2024).
- The severity formula text refers to symbols D, P and A that do not appear in the formula as written.
- "Report Organization" lists Chapters 4–7, which the current document does not contain yet.
- The Abstract mentions an LLM-generated report, which the methodology does not mention (U19).
