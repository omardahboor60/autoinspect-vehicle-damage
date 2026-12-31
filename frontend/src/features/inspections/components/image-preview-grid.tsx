"use client";

import { CircleCheck, LoaderCircle, Trash2, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/input";
import { VIEW_ANGLES, type ViewAngle } from "@/features/inspections/constants";
import type { LocalImage } from "@/features/inspections/local-images";
import { formatBytes } from "@/lib/utils";

export type UploadState =
  | { state: "pending" }
  | { state: "uploading"; progress: number }
  | { state: "uploaded" }
  | { state: "failed"; error: string };

interface ImagePreviewGridProps {
  images: LocalImage[];
  onRemove: (id: string) => void;
  onViewChange: (id: string, view: ViewAngle | "") => void;
  /** Per-image upload progress, keyed by local image id. */
  uploads?: Record<string, UploadState>;
  /** Disable editing while a save is running. */
  locked?: boolean;
}

function UploadStatus({ status }: { status: UploadState | undefined }) {
  if (!status || status.state === "pending") return null;
  if (status.state === "uploading") {
    const pct = Math.round(status.progress * 100);
    return (
      <div className="flex flex-col gap-1" role="status">
        <div className="text-muted-foreground flex items-center gap-1.5 text-xs">
          <LoaderCircle aria-hidden="true" className="size-3.5 animate-spin" />
          Uploading… {pct}%
        </div>
        <div
          className="h-1.5 overflow-hidden rounded-full bg-white/[0.06]"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          aria-label="Upload progress"
        >
          <div className="bg-highlight h-full transition-[width]" style={{ width: `${pct}%` }} />
        </div>
      </div>
    );
  }
  if (status.state === "uploaded") {
    return (
      <p className="flex items-center gap-1.5 text-xs text-emerald-200" role="status">
        <CircleCheck aria-hidden="true" className="size-3.5" />
        Uploaded
      </p>
    );
  }
  return (
    <p className="text-destructive flex items-start gap-1.5 text-xs font-medium" role="alert">
      <TriangleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      {status.error}
    </p>
  );
}

export function ImagePreviewGrid({
  images,
  onRemove,
  onViewChange,
  uploads,
  locked,
}: ImagePreviewGridProps) {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-label="Selected images">
      {images.map((img, index) => {
        const selectId = `view-${img.id}`;
        const status = uploads?.[img.id];
        const uploaded = status?.state === "uploaded";
        return (
          <li key={img.id} className="overflow-hidden rounded-xl border bg-[#0b1220]">
            <div className="relative aspect-[4/3] bg-black/40">
              {/* Local object URL preview; next/image does not apply to blob: URLs. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={img.url}
                alt={`Selected photo ${index + 1}: ${img.file.name}`}
                className="size-full object-contain"
              />
              <span className="absolute top-2 left-2 rounded-md bg-black/70 px-2 py-0.5 font-mono text-[11px] text-white">
                {index + 1}
              </span>
            </div>
            <div className="flex flex-col gap-3 p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium" title={img.file.name}>
                    {img.file.name}
                  </p>
                  <p className="text-muted-foreground font-mono text-[11px]">
                    {img.width}×{img.height} · {formatBytes(img.file.size)}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => onRemove(img.id)}
                  disabled={locked || uploaded}
                  aria-label={`Remove ${img.file.name}`}
                  className="hover:text-destructive"
                >
                  <Trash2 />
                </Button>
              </div>
              <UploadStatus status={status} />
              <div className="flex flex-col gap-1.5">
                <label htmlFor={selectId} className="text-muted-foreground text-xs">
                  View angle (optional)
                </label>
                <NativeSelect
                  id={selectId}
                  value={img.view}
                  disabled={locked || uploaded}
                  onChange={(e) => onViewChange(img.id, e.target.value as ViewAngle | "")}
                  className="h-9"
                >
                  <option value="">Not specified</option>
                  {VIEW_ANGLES.map((v) => (
                    <option key={v.value} value={v.value}>
                      {v.label}
                    </option>
                  ))}
                </NativeSelect>
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
