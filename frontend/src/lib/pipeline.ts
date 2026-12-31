import type { LucideIcon } from "lucide-react";
import { Calculator, Crosshair, FileText, Gauge, Layers, Link2, Upload } from "lucide-react";

/**
 * The research pipeline (PROJECT_UNDERSTANDING.md §7) and the state of every stage in the
 * project. The dashboard replaces it with the live state when the backend reports a stage as
 * available (trained model or calibrated settings in use).
 */

export type StageKind = "input" | "model" | "rule" | "output";

export type IntegrationState =
  | "available" // works in the application
  | "not_trained" // model not trained yet
  | "not_calibrated" // depends on calibration that has not happened
  | "data_pending"; // depends on data not yet collected

export interface PipelineStage {
  id: string;
  step: number;
  title: string;
  short: string;
  description: string;
  method: string;
  kind: StageKind;
  icon: LucideIcon;
  integration: { state: IntegrationState; label: string; detail: string };
}

export const pipelineStages: PipelineStage[] = [
  {
    id: "upload",
    step: 1,
    title: "Upload Vehicle Images",
    short: "Upload",
    description:
      "The user provides one or more photographs of the vehicle's exterior. Images are processed individually.",
    method: "Input",
    kind: "input",
    icon: Upload,
    integration: {
      state: "available",
      label: "Available",
      detail: "Photos are checked, cleaned of location data and stored privately.",
    },
  },
  {
    id: "part-segmentation",
    step: 2,
    title: "Vehicle-Part Segmentation",
    short: "Parts",
    description:
      "A segmentation model identifies visible exterior components such as doors, bumpers, hood, fenders, windows and lights, and outlines their boundaries.",
    method: "Segmentation model (Car Parts dataset)",
    kind: "model",
    icon: Layers,
    integration: {
      state: "not_trained",
      label: "Model not trained",
      detail: "Training setup is ready; the training itself has not been run.",
    },
  },
  {
    id: "damage-segmentation",
    step: 3,
    title: "Damage Detection & Segmentation",
    short: "Damage",
    description:
      "A separate instance-segmentation model locates visible damage, classifies its type and outlines its irregular shape.",
    method: "Instance segmentation (VehiDE dataset)",
    kind: "model",
    icon: Crosshair,
    integration: {
      state: "not_trained",
      label: "Model not trained",
      detail: "Training setup is ready; the training itself has not been run.",
    },
  },
  {
    id: "association",
    step: 4,
    title: "Damage-to-Part Association",
    short: "Association",
    description:
      "Spatial overlap between damage masks and part masks links each damage to the affected component. Uncertain cases are reported as such, never forced.",
    method: "Spatial post-processing",
    kind: "rule",
    icon: Link2,
    integration: {
      state: "not_calibrated",
      label: "Not calibrated",
      detail: "The matching is built; its two limits are chosen on validation predictions.",
    },
  },
  {
    id: "severity",
    step: 5,
    title: "Severity Estimation",
    short: "Severity",
    description:
      "The damage type decides between Minor, Moderate and Severe. The damage ratio, the damaged area of a part divided by that part's visible area, is shown next to it.",
    method: "Rule by damage type + damage ratio",
    kind: "rule",
    icon: Gauge,
    integration: {
      state: "not_calibrated",
      label: "Not calibrated",
      detail: "No severity rule is active on this server.",
    },
  },
  {
    id: "cost",
    step: 6,
    title: "Repair-Cost Estimation",
    short: "Cost",
    description:
      "A regression model estimates a preliminary repair cost from structured features: affected part, damage type, severity and, where available, repair action.",
    method: "ML regression (XGBoost candidate)",
    kind: "model",
    icon: Calculator,
    integration: {
      state: "data_pending",
      label: "Data not collected",
      detail: "Requires a custom repair-cost dataset that is not yet collected.",
    },
  },
  {
    id: "report",
    step: 7,
    title: "Inspection Report",
    short: "Report",
    description:
      "Validated results are presented as a structured, understandable report with clear limitations. Missing results stay visibly missing.",
    method: "Structured reporting",
    kind: "output",
    icon: FileText,
    integration: {
      state: "available",
      label: "Available",
      detail: "A PDF report can be created from every finished analysis.",
    },
  },
];

export const stageKindLabel: Record<StageKind, string> = {
  input: "Input",
  model: "Learned model",
  rule: "Deterministic step",
  output: "Output",
};
