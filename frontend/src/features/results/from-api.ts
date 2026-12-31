import type { ImageAnalysisView } from "@/features/results/types";
import type { AnalysisResults } from "@/lib/api/schemas";

/** Stored results of the backend in the shape of the viewer, keyed by photo id. */
export function toAnalyses(results: AnalysisResults): Record<string, ImageAnalysisView> {
  const version = (task: string) => {
    const found = results.model_versions.find((m) => m.task === task);
    return found ? `${found.name} ${found.version}` : null;
  };
  const modelVersions = {
    part: version("part_segmentation"),
    damage: version("damage_segmentation"),
  };
  return Object.fromEntries(
    results.images.map((image) => [
      image.image.image_id,
      {
        status: image.status,
        errorCode: image.error_code,
        parts: image.parts.map(toInstance),
        findings: image.findings.map((f) => ({
          damage: toInstance(f.damage),
          association: {
            status: f.association.status,
            partRef: f.association.part_ref,
            intersectionPx: f.association.intersection_px,
            damageCoverage: f.association.damage_coverage,
            candidates: f.association.candidates.map((c) => ({
              partRef: c.part_ref,
              intersectionPx: c.intersection_px,
              damageCoverage: c.damage_coverage,
            })),
            reason: f.association.reason,
          },
          severity: {
            status: f.severity.status,
            damageRatio: f.severity.damage_ratio,
            severity: f.severity.severity,
            reason: f.severity.reason,
          },
          cost: {
            status: f.cost.status,
            currency: f.cost.currency,
            pointEstimate: f.cost.point_estimate,
            interval: f.cost.interval,
            reason: f.cost.reason,
          },
        })),
        modelVersions,
      },
    ]),
  );
}

type ApiInstance = AnalysisResults["images"][number]["parts"][number];

function toInstance(i: ApiInstance) {
  return {
    classIndex: i.class_index,
    classLabel: i.class_label,
    confidence: i.confidence,
    mask: i.mask,
    bboxXywh: i.bbox_xywh,
    areaPx: i.area_px,
  };
}
