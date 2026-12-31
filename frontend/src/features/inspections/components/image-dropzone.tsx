"use client";

import { ImagePlus } from "lucide-react";
import * as React from "react";

import {
  ACCEPTED_EXTENSIONS,
  MAX_IMAGE_BYTES,
  MAX_IMAGES_PER_INSPECTION,
} from "@/features/inspections/constants";
import { cn, formatBytes } from "@/lib/utils";

interface ImageDropzoneProps {
  onFiles: (files: File[]) => void;
  disabled?: boolean;
  busy?: boolean;
  remaining: number;
  invalid?: boolean;
  describedBy?: string;
}

/**
 * Drag-and-drop + click/keyboard file picker. The native file input keeps it
 * accessible; the surrounding label provides the large target.
 */
export function ImageDropzone({
  onFiles,
  disabled,
  busy,
  remaining,
  invalid,
  describedBy,
}: ImageDropzoneProps) {
  const inputRef = React.useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = React.useState(false);
  const inputId = React.useId();
  const isDisabled = disabled || remaining <= 0;

  const handleFiles = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    onFiles(Array.from(list));
  };

  return (
    <label
      htmlFor={inputId}
      onDragEnter={(e) => {
        e.preventDefault();
        if (!isDisabled) setDragging(true);
      }}
      onDragOver={(e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = isDisabled ? "none" : "copy";
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (!isDisabled) handleFiles(e.dataTransfer.files);
      }}
      className={cn(
        "group relative flex cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
        "has-[input:focus-visible]:border-highlight has-[input:focus-visible]:ring-highlight/30 has-[input:focus-visible]:ring-2",
        dragging
          ? "border-highlight bg-highlight/[0.06]"
          : "border-border-strong hover:border-highlight/50 bg-white/[0.015] hover:bg-white/[0.03]",
        invalid && !dragging && "border-destructive/60",
        isDisabled && "pointer-events-none opacity-50",
      )}
    >
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        multiple
        accept={ACCEPTED_EXTENSIONS}
        className="sr-only"
        disabled={isDisabled}
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        onChange={(e) => {
          handleFiles(e.target.files);
          // Allow selecting the same file again after removing it.
          e.target.value = "";
        }}
      />
      <div className="border-primary/30 bg-primary/10 flex size-12 items-center justify-center rounded-xl border text-blue-300 transition-transform group-hover:scale-105">
        <ImagePlus aria-hidden="true" className="size-6" />
      </div>
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium">
          {busy ? "Checking images…" : "Drag photos here, or click to browse"}
        </p>
        <p className="text-muted-foreground text-xs">
          JPEG, PNG or WebP · up to {formatBytes(MAX_IMAGE_BYTES)} each · up to{" "}
          {MAX_IMAGES_PER_INSPECTION} images ({remaining} remaining)
        </p>
      </div>
    </label>
  );
}
