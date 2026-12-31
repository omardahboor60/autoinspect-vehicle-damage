/**
 * Research content for the public site.
 * SOURCE: docs/AutoInspect_AI_Research.docx (Chapters 1–3), summarised in
 * docs/PROJECT_UNDERSTANDING.md. Do not add claims that are not in the report.
 * Dataset figures are the report's reported values, not audited counts.
 */

export const overview =
  "AutoInspect AI investigates an integrated artificial-intelligence framework that transforms vehicle images into a structured damage assessment, connecting the affected vehicle component, the damage type and location, the damage severity and an estimated repair cost.";

export const researchProblem = [
  "Vehicle damage assessment is traditionally performed through manual inspection, which can be time-consuming, subjective and dependent on the evaluator's experience.",
  "Automating it is difficult: damage varies in size, shape, location and appearance, and lighting, reflections, shadows, camera angle, background and image quality make real damage hard to distinguish from normal surfaces.",
  "Detection alone is not enough. Severity depends on the extent of damage relative to the affected component, and repair cost depends on the part, the damage, its severity, the repair action, labour and parts prices.",
  "The research problem is therefore to develop a reliable AI-based mechanism that turns vehicle images into a structured, practically meaningful assessment, linking what is damaged, where, how severely, and at what expected cost.",
];

export const researchGap =
  "Prior studies addressed damage detection, part-aware severity and repair-cost prediction largely in isolation or with partial integration. The gap addressed here is a coherent, interpretable multi-stage framework that connects vehicle-part identification, damage localisation and classification, severity estimation and context-dependent repair-cost estimation for visible exterior damage.";

export const objectives = [
  "Develop a computer-vision mechanism for identifying relevant vehicle components and detecting visible damage from vehicle images.",
  "Investigate appropriate deep-learning techniques for localising and classifying different types of vehicle damage.",
  "Develop a mechanism for estimating damage severity from visual damage characteristics and information about the affected component.",
  "Develop a machine-learning approach for estimating repair cost from the affected component, damage characteristics and estimated severity.",
  "Integrate part identification, damage detection and classification, severity estimation and cost estimation into a coherent multi-stage pipeline.",
  "Evaluate the framework using appropriate metrics for each stage.",
  "Analyse the strengths, limitations and practical applicability of the system as an initial assessment tool.",
];

export const researchQuestions = [
  "How effectively can computer vision and deep learning identify affected components and detect and classify visible damage?",
  "To what extent can part and damage information be used to estimate damage severity?",
  "To what extent can structured assessment information be used to estimate repair costs?",
  "How can the individual stages be integrated into a coherent multi-stage framework?",
  "How does the performance of individual stages influence end-to-end reliability?",
  "What are the main limitations under varying real-world image conditions?",
];

export const contributions = [
  {
    title: "Connected assessment pipeline",
    body: "Links the affected component, damage type and location, severity and repair-cost estimate, rather than treating detection, severity and cost as independent tasks.",
  },
  {
    title: "Information sharing between stages",
    body: "Examines whether part and damage information improves severity estimation, and whether severity improves repair-cost estimation.",
  },
  {
    title: "Error-propagation analysis",
    body: "Studies how errors in part identification or damage detection affect severity and cost in a multi-stage system.",
  },
  {
    title: "Evaluation workflow",
    body: "Establishes a workflow for evaluating both individual components and the complete pipeline with task-appropriate measures.",
  },
];

export interface DatasetInfo {
  name: string;
  source: string;
  purpose: string;
  stats: { label: string; value: string }[];
  notes: string;
}

export const datasets: DatasetInfo[] = [
  {
    name: "Car Parts and Car Damages Dataset (vehicle-parts subset)",
    source: "Humans in the Loop",
    purpose: "Vehicle-part segmentation",
    stats: [
      { label: "Images", value: "998" },
      { label: "Part classes", value: "21" },
      { label: "Annotation", value: "Polygons" },
    ],
    notes:
      "Exterior components such as bumpers, doors, hood, trunk, fenders, quarter panels, roof, lights, windows, mirrors, wheels and grille. Only the vehicle-parts subset is used.",
  },
  {
    name: "VehiDE (Vehicle Damage Detection Dataset)",
    source: "Huynh et al., 2023",
    purpose: "Damage localisation, classification and segmentation",
    stats: [
      { label: "Images", value: "13,945" },
      { label: "Damage instances", value: "32,000+" },
      { label: "Categories", value: "8" },
    ],
    notes:
      "Categories cover dents, scratches, broken glass, lost parts, punctures, torn components, broken lights and non-damage examples.",
  },
];

export const splitTable = {
  headers: ["Dataset", "Total", "Training (80%)", "Validation (10%)", "Testing (10%)"],
  rows: [
    ["Car Parts", "998", "798", "100", "100"],
    ["VehiDE", "13,945", "11,156", "1,394", "1,395"],
    ["Total", "14,943", "11,954", "1,494", "1,495"],
  ],
};

export const evaluationPlan = [
  { stage: "Vehicle-part segmentation", metrics: "IoU, precision, recall, F1-score, mAP" },
  { stage: "Damage detection & segmentation", metrics: "Precision, recall, F1-score, IoU, mAP" },
  { stage: "Severity estimation", metrics: "Calibrated against manually reviewed reference cases" },
  { stage: "Repair-cost estimation", metrics: "MAE, RMSE, R²" },
  { stage: "End-to-end pipeline", metrics: "Evaluation on unseen images with error analysis" },
];

export const inScope = [
  "Image-based assessment of externally visible body damage, such as dents, scratches, cracks and broken glass or lights",
  "Identifying the affected exterior vehicle component",
  "Estimating damage severity from damage extent relative to the part",
  "Preliminary, AI-supported repair-cost estimates",
  "Structured inspection reports",
];

export const outOfScope = [
  "Hidden mechanical, electrical or internal structural damage",
  "Safety, roadworthiness or structural certification",
  "Insurance-claim approval or fraud detection",
  "Accident reconstruction or liability determination",
  "Vehicle valuation, repair scheduling or parts ordering",
];

export const limitations = [
  "Analysis relies only on visual evidence; hidden damage cannot be assessed.",
  "Lighting, reflections, viewing angle, occlusion and image resolution may affect performance.",
  "Dataset availability and variation in vehicle design and damage appearance limit generalisation.",
  "The damage ratio is a heuristic indicator that depends on segmentation quality and viewpoint.",
  "Severity is estimated from the damage type by a rule of the project; no repair professional has confirmed it.",
  "Repair costs vary by location, labour rates, parts prices and workshop, and depend on a custom cost dataset.",
  "Errors made in earlier stages can carry over into severity and cost estimates.",
];
