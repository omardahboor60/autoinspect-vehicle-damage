"use client";

import * as React from "react";

import { decodeRle } from "@/features/results/lib/rle";
import type { RleMask } from "@/features/results/types";

export interface OverlayMask {
  key: string;
  mask: RleMask;
  /** Hex colour, e.g. "#22d3ee". */
  color: string;
  highlighted?: boolean;
}

interface MaskOverlayProps {
  width: number;
  height: number;
  masks: OverlayMask[];
  /** 0–1 */
  opacity: number;
  className?: string;
}

function hexToRgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/**
 * Paints decoded RLE masks onto a canvas at canonical image resolution.
 * CSS scales the canvas to the displayed image, so overlays stay aligned at
 * any viewport size. Highlighted masks are drawn stronger.
 */
export function MaskOverlay({ width, height, masks, opacity, className }: MaskOverlayProps) {
  const canvasRef = React.useRef<HTMLCanvasElement>(null);

  // Decoding is the expensive part; keep it independent of opacity changes.
  const decoded = React.useMemo(() => {
    try {
      return {
        ok: true as const,
        items: masks.map((m) => {
          if (m.mask.size[0] !== height || m.mask.size[1] !== width) {
            throw new Error("Mask size does not match image size");
          }
          return { ...m, bits: decodeRle(m.mask), rgb: hexToRgb(m.color) };
        }),
      };
    } catch (e) {
      return { ok: false as const, message: e instanceof Error ? e.message : "Invalid mask" };
    }
  }, [masks, width, height]);

  React.useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    ctx.clearRect(0, 0, width, height);
    if (!decoded.ok) return;
    const image = ctx.createImageData(width, height);
    const data = image.data;
    for (const item of decoded.items) {
      const alpha = Math.round(255 * Math.min(1, opacity * (item.highlighted ? 1.4 : 1)));
      const [r, g, b] = item.rgb;
      for (let i = 0; i < item.bits.length; i++) {
        if (!item.bits[i]) continue;
        const o = i * 4;
        data[o] = r;
        data[o + 1] = g;
        data[o + 2] = b;
        data[o + 3] = Math.max(data[o + 3] ?? 0, alpha);
      }
    }
    ctx.putImageData(image, 0, 0);
  }, [decoded, opacity, width, height]);

  const error = decoded.ok ? null : decoded.message;

  return (
    <>
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        aria-hidden="true"
        className={className ?? "pointer-events-none absolute inset-0 size-full"}
      />
      {error ? (
        <p
          role="alert"
          className="bg-destructive/90 absolute inset-x-2 bottom-2 rounded-md px-2 py-1 text-xs text-white"
        >
          Overlay could not be drawn: {error}
        </p>
      ) : null}
    </>
  );
}
