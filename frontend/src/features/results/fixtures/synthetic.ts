/**
 * SYNTHETIC FIXTURE: FOR COMPONENT DEVELOPMENT ONLY.
 *
 * Geometric shapes on a generated canvas, used to exercise the results viewer
 * (RLE decoding, overlays, finding cards, every status branch) before any model
 * exists. It contains NO vehicle photo, NO model output and NO model confidence.
 * Labels are deliberately "fixture_*". Severity stays uncalibrated and no cost is
 * produced, exactly as the real system must behave today.
 *
 * Import restriction: only src/app/dev/** may import this module (see eslint.config.mjs).
 */
import { damageRatio, encodeRle, intersectionArea, maskArea } from "@/features/results/lib/rle";
import type {
  Association,
  DamageFinding,
  ImageAnalysisView,
  Instance,
  ViewerImage,
} from "@/features/results/types";

const W = 640;
const H = 400;

type Shape =
  | { kind: "rect"; x0: number; y0: number; x1: number; y1: number }
  | { kind: "ellipse"; cx: number; cy: number; rx: number; ry: number };

function rasterize(shape: Shape): Uint8Array {
  const m = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const inside =
        shape.kind === "rect"
          ? x >= shape.x0 && x < shape.x1 && y >= shape.y0 && y < shape.y1
          : ((x - shape.cx) / shape.rx) ** 2 + ((y - shape.cy) / shape.ry) ** 2 <= 1;
      if (inside) m[y * W + x] = 1;
    }
  }
  return m;
}

function bbox(mask: Uint8Array): [number, number, number, number] {
  let minX = W,
    minY = H,
    maxX = -1,
    maxY = -1;
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      if (!mask[y * W + x]) continue;
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
  }
  return maxX < 0 ? [0, 0, 0, 0] : [minX, minY, maxX - minX + 1, maxY - minY + 1];
}

function toInstance(label: string, index: number, bits: Uint8Array): Instance {
  const rle = encodeRle(bits, H, W);
  return {
    classIndex: index,
    classLabel: label,
    confidence: null, // no model, so no score
    mask: { encoding: "coco_rle", size: rle.size, counts: rle.counts },
    bboxXywh: bbox(bits),
    areaPx: maskArea(bits),
  };
}

const partShapes: { label: string; shape: Shape }[] = [
  { label: "fixture_part_a", shape: { kind: "rect", x0: 60, y0: 90, x1: 320, y1: 330 } },
  { label: "fixture_part_b", shape: { kind: "rect", x0: 320, y0: 90, x1: 580, y1: 330 } },
];

const damageShapes: { shape: Shape; expect: Association["status"] }[] = [
  { shape: { kind: "ellipse", cx: 190, cy: 210, rx: 55, ry: 32 }, expect: "assigned" },
  { shape: { kind: "ellipse", cx: 320, cy: 265, rx: 45, ry: 26 }, expect: "ambiguous" },
  { shape: { kind: "ellipse", cx: 605, cy: 48, rx: 24, ry: 18 }, expect: "unassigned" },
];

function buildImageSvg(): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
<rect width="${W}" height="${H}" fill="#0f172a"/>
<g fill="none" stroke="#1e293b">${Array.from({ length: 20 }, (_, i) => `<path d="M${i * 32} 0V${H}"/>`).join("")}${Array.from({ length: 13 }, (_, i) => `<path d="M0 ${i * 32}H${W}"/>`).join("")}</g>
<rect x="60" y="90" width="260" height="240" fill="#334155"/>
<rect x="320" y="90" width="260" height="240" fill="#475569"/>
<text x="190" y="120" fill="#cbd5e1" font-family="monospace" font-size="13" text-anchor="middle">FIXTURE PART A</text>
<text x="450" y="120" fill="#e2e8f0" font-family="monospace" font-size="13" text-anchor="middle">FIXTURE PART B</text>
<ellipse cx="190" cy="210" rx="55" ry="32" fill="#1e293b"/>
<ellipse cx="320" cy="265" rx="45" ry="26" fill="#1e293b"/>
<ellipse cx="605" cy="48" rx="24" ry="18" fill="#1e293b"/>
<text x="320" y="375" fill="#e879f9" font-family="monospace" font-size="15" font-weight="bold" text-anchor="middle">SYNTHETIC FIXTURE · NOT A VEHICLE PHOTO · NOT MODEL OUTPUT</text>
</svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

export interface SyntheticFixture {
  images: ViewerImage[];
  analyses: Record<string, ImageAnalysisView>;
}

export function buildSyntheticFixture(): SyntheticFixture {
  const partBits = partShapes.map((p) => rasterize(p.shape));
  const parts = partShapes.map((p, i) => toInstance(p.label, i, partBits[i]!));

  const findings: DamageFinding[] = damageShapes.map((d) => {
    const bits = rasterize(d.shape);
    const dArea = maskArea(bits);
    const candidates = partBits
      .map((pb, partRef) => {
        const inter = intersectionArea(bits, pb);
        return { partRef, intersectionPx: inter, damageCoverage: dArea ? inter / dArea : 0 };
      })
      .filter((c) => c.intersectionPx > 0)
      .sort((a, b) => b.damageCoverage - a.damageCoverage);

    // Statuses are fixed per shape: the association algorithm's thresholds are an
    // open research decision (U6) and are intentionally not implemented here.
    const best = candidates[0];
    const association: Association =
      d.expect === "assigned" && best
        ? {
            status: "assigned",
            partRef: best.partRef,
            intersectionPx: best.intersectionPx,
            damageCoverage: best.damageCoverage,
            candidates,
            reason: null,
          }
        : {
            status: d.expect,
            partRef: null,
            intersectionPx: null,
            damageCoverage: null,
            candidates,
            reason: d.expect === "ambiguous" ? "fixture_spans_two_parts" : "no_overlap",
          };

    const ratio =
      association.status === "assigned" && association.partRef !== null
        ? damageRatio(bits, partBits[association.partRef]!)
        : null;

    return {
      damage: toInstance("fixture_damage", 0, bits),
      association,
      severity:
        association.status === "assigned"
          ? { status: "uncalibrated", damageRatio: ratio, severity: null, reason: null }
          : {
              status: "not_assessable",
              damageRatio: null,
              severity: null,
              reason: "association_not_assigned",
            },
      cost:
        association.status === "assigned"
          ? {
              status: "model_unavailable",
              currency: null,
              pointEstimate: null,
              interval: null,
              reason: "no_cost_model_registered",
            }
          : {
              status: "not_estimable",
              currency: null,
              pointEstimate: null,
              interval: null,
              reason: "association_not_assigned",
            },
    };
  });

  const image: ViewerImage = {
    id: "fixture-image-1",
    src: buildImageSvg(),
    name: "synthetic-fixture.svg",
    width: W,
    height: H,
  };
  const emptyImage: ViewerImage = {
    ...image,
    id: "fixture-image-2",
    name: "synthetic-fixture-no-findings.svg",
  };
  const failedImage: ViewerImage = {
    ...image,
    id: "fixture-image-3",
    name: "synthetic-fixture-failed.svg",
  };

  return {
    images: [image, emptyImage, failedImage],
    analyses: {
      [image.id]: {
        status: "processed",
        errorCode: null,
        parts,
        findings,
        modelVersions: { part: null, damage: null },
      },
      [emptyImage.id]: {
        status: "processed",
        errorCode: null,
        parts,
        findings: [],
        modelVersions: { part: null, damage: null },
      },
      [failedImage.id]: {
        status: "failed",
        errorCode: "FIXTURE_SIMULATED_FAILURE",
        parts: [],
        findings: [],
        modelVersions: { part: null, damage: null },
      },
    },
  };
}
