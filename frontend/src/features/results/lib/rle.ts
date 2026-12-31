/**
 * COCO run-length encoding utilities (AI_INTEGRATION_PLAN.md §4).
 *
 * COCO RLE runs are over the COLUMN-MAJOR flattening of an H×W binary mask and
 * always start with a run of zeros. Decoded masks here are ROW-MAJOR Uint8Arrays
 * (index = y * width + x) so they can be painted directly into ImageData.
 *
 * This module has no imports so it can also be exercised directly by Node scripts.
 */

export interface RleLike {
  size: [number, number];
  counts: string | number[];
}

/** Decode a COCO compressed counts string (port of pycocotools `rleFrString`). */
export function decodeCountsString(s: string): number[] {
  const counts: number[] = [];
  let p = 0;
  while (p < s.length) {
    let x = 0;
    let k = 0;
    let more = 1;
    while (more) {
      const c = s.charCodeAt(p) - 48;
      x |= (c & 0x1f) << (5 * k);
      more = c & 0x20;
      p++;
      k++;
      if (!more && c & 0x10) x |= -1 << (5 * k);
    }
    const m = counts.length;
    if (m > 2) x += counts[m - 2] ?? 0;
    counts.push(x);
  }
  return counts;
}

/** Decode to a row-major binary mask (1 = inside). Throws on malformed input. */
export function decodeRle(rle: RleLike): Uint8Array {
  const [h, w] = rle.size;
  const counts = typeof rle.counts === "string" ? decodeCountsString(rle.counts) : rle.counts;
  const total = h * w;
  const out = new Uint8Array(total);
  let idx = 0;
  let value = 0;
  for (const run of counts) {
    if (run < 0 || idx + run > total) throw new Error("Malformed RLE: runs exceed mask size");
    if (value === 1) {
      for (let i = idx; i < idx + run; i++) {
        // column-major i -> (row = i % h, col = floor(i / h))
        const row = i % h;
        const col = (i - row) / h;
        out[row * w + col] = 1;
      }
    }
    idx += run;
    value ^= 1;
  }
  if (idx !== total) throw new Error("Malformed RLE: runs do not cover the mask");
  return out;
}

/** Encode a row-major binary mask as uncompressed COCO counts. Used by fixtures and checks. */
export function encodeRle(mask: Uint8Array, h: number, w: number): RleLike {
  const counts: number[] = [];
  let value = 0;
  let run = 0;
  for (let col = 0; col < w; col++) {
    for (let row = 0; row < h; row++) {
      const v = mask[row * w + col] ? 1 : 0;
      if (v === value) {
        run++;
      } else {
        counts.push(run);
        run = 1;
        value = v;
      }
    }
  }
  counts.push(run);
  return { size: [h, w], counts };
}

export function maskArea(mask: Uint8Array): number {
  let n = 0;
  for (let i = 0; i < mask.length; i++) n += mask[i] ?? 0;
  return n;
}

export function intersectionArea(a: Uint8Array, b: Uint8Array): number {
  if (a.length !== b.length) throw new Error("Masks must share the same pixel frame");
  let n = 0;
  for (let i = 0; i < a.length; i++) if (a[i] && b[i]) n++;
  return n;
}

/**
 * Damage ratio from the research report: Area(Damage ∩ Part) / Area(Part).
 * Returns null for a degenerate (empty) part mask. Severity categories are NOT
 * derived here: thresholds are uncalibrated and must come from a versioned config.
 */
export function damageRatio(damage: Uint8Array, part: Uint8Array): number | null {
  const partArea = maskArea(part);
  if (partArea === 0) return null;
  return intersectionArea(damage, part) / partArea;
}
