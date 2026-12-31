/**
 * Frontend view of the inference result contracts (AI_INTEGRATION_PLAN.md §2.2).
 * The backend will be the source of these objects; the frontend never creates
 * them for real user images.
 */

export interface RleMask {
  encoding: "coco_rle";
  /** [height, width] of the canonical image, in pixels. */
  size: [number, number];
  /** COCO compressed RLE string, or uncompressed run lengths (column-major). */
  counts: string | number[];
}

export interface Instance {
  classIndex: number;
  classLabel: string;
  /** Model score in [0, 1]. `null` only in synthetic fixtures, which have no model. */
  confidence: number | null;
  mask: RleMask;
  bboxXywh: [number, number, number, number];
  areaPx: number;
}

export type PartInstance = Instance;
export type DamageInstance = Instance;

export interface AssociationCandidate {
  partRef: number;
  intersectionPx: number;
  damageCoverage: number;
}

export interface Association {
  status: "assigned" | "ambiguous" | "unassigned";
  partRef: number | null;
  intersectionPx: number | null;
  /** |D ∩ P| / |D| */
  damageCoverage: number | null;
  candidates: AssociationCandidate[];
  reason: string | null;
}

export interface SeverityResult {
  status: "assessed" | "uncalibrated" | "not_assessable";
  /** |D ∩ P| / |P| */
  damageRatio: number | null;
  severity: "minor" | "moderate" | "severe" | null;
  reason: string | null;
}

export interface CostResult {
  status: "estimated" | "model_unavailable" | "not_estimable";
  currency: string | null;
  pointEstimate: number | null;
  interval: [number, number] | null;
  reason: string | null;
}

export interface DamageFinding {
  damage: DamageInstance;
  association: Association;
  severity: SeverityResult;
  cost: CostResult;
}

export interface ImageAnalysisView {
  status: "pending" | "processed" | "failed";
  errorCode: string | null;
  parts: PartInstance[];
  findings: DamageFinding[];
  /** Registered model version labels used for this analysis. */
  modelVersions: { part: string | null; damage: string | null };
}

export interface ViewerImage {
  id: string;
  src: string;
  name: string;
  width: number;
  height: number;
}
