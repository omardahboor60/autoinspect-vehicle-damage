"use client";

import { Ban, Crosshair, ImageOff } from "lucide-react";
import * as React from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { Badge } from "@/components/ui/badge";
import { FindingCard } from "@/features/results/components/finding-card";
import { LayerControls, type LayerState } from "@/features/results/components/layer-controls";
import { MaskOverlay, type OverlayMask } from "@/features/results/components/mask-overlay";
import type { ImageAnalysisView, ViewerImage } from "@/features/results/types";
import { cn } from "@/lib/utils";

const PART_COLOR = "#22d3ee";
const DAMAGE_COLOR = "#f97316";

interface ResultsViewerProps {
  images: ViewerImage[];
  /**
   * Analyses keyed by image id, or `null` when no analysis exists. In "live" mode
   * these must come from the backend; this component never generates results.
   */
  analyses: Record<string, ImageAnalysisView> | null;
  mode?: "live" | "fixture";
  unavailableTitle?: string;
  unavailableDescription?: string;
}

interface StageSummary {
  label: string;
  value: string;
}

function summarize(analysis: ImageAnalysisView | undefined): StageSummary[] {
  if (!analysis) {
    return [
      "Part segmentation",
      "Damage segmentation",
      "Association",
      "Severity",
      "Repair cost",
    ].map((label) => ({ label, value: "Unavailable" }));
  }
  if (analysis.status !== "processed") {
    const value = analysis.status === "failed" ? "Failed" : "Pending";
    return [
      "Part segmentation",
      "Damage segmentation",
      "Association",
      "Severity",
      "Repair cost",
    ].map((label) => ({ label, value }));
  }
  const f = analysis.findings;
  const count = (pred: (x: (typeof f)[number]) => boolean) => f.filter(pred).length;
  return [
    { label: "Part segmentation", value: `${analysis.parts.length} part regions` },
    { label: "Damage segmentation", value: `${f.length} damage instances` },
    {
      label: "Association",
      value: `${count((x) => x.association.status === "assigned")} assigned · ${count((x) => x.association.status !== "assigned")} uncertain`,
    },
    {
      label: "Severity",
      value: `${count((x) => x.severity.status === "assessed")} assessed · ${count((x) => x.severity.status === "uncalibrated")} uncalibrated`,
    },
    { label: "Repair cost", value: `${count((x) => x.cost.status === "estimated")} estimated` },
  ];
}

export function ResultsViewer({
  images,
  analyses,
  mode = "live",
  unavailableTitle = "Analysis not available",
  unavailableDescription = "Automated analysis has not been integrated yet. No parts, damage, severity or cost results exist for these images.",
}: ResultsViewerProps) {
  const [selectedId, setSelectedId] = React.useState<string | null>(images[0]?.id ?? null);
  const [activeFinding, setActiveFinding] = React.useState<number | null>(null);
  const [layers, setLayers] = React.useState<LayerState>({
    parts: true,
    damage: true,
    opacity: 45,
  });

  const selected = images.find((i) => i.id === selectedId) ?? images[0] ?? null;
  const analysis = selected && analyses ? analyses[selected.id] : undefined;
  const hasResults = analysis?.status === "processed";

  const overlayMasks = React.useMemo<OverlayMask[]>(() => {
    if (!analysis || analysis.status !== "processed") return [];
    const masks: OverlayMask[] = [];
    if (layers.parts) {
      analysis.parts.forEach((p, i) =>
        masks.push({ key: `p${i}`, mask: p.mask, color: PART_COLOR }),
      );
    }
    if (layers.damage) {
      analysis.findings.forEach((f, i) =>
        masks.push({
          key: `d${i}`,
          mask: f.damage.mask,
          color: DAMAGE_COLOR,
          highlighted: activeFinding === i,
        }),
      );
    }
    return masks;
  }, [analysis, layers.parts, layers.damage, activeFinding]);

  if (!selected) {
    return (
      <EmptyState
        icon={ImageOff}
        title="No images to display"
        description="Images for this inspection are not available. Inspection storage is not connected yet."
      />
    );
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[1.6fr_1fr]">
      <div className="flex min-w-0 flex-col gap-4">
        <figure className="flex flex-col gap-2">
          <div
            className="relative mx-auto overflow-hidden rounded-xl border bg-black/50"
            style={{
              aspectRatio: `${selected.width} / ${selected.height}`,
              // Fit within 70% of the viewport height while keeping the exact aspect ratio,
              // so the overlay canvas stays aligned with the image.
              width: `min(100%, calc(70vh * ${selected.width / selected.height}))`,
            }}
          >
            {/* Local or authorised image URL; next/image is not used for blob:/signed URLs. */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={selected.src}
              alt={`Inspection image: ${selected.name}`}
              className="absolute inset-0 size-full object-fill"
            />
            {hasResults ? (
              <MaskOverlay
                width={selected.width}
                height={selected.height}
                masks={overlayMasks}
                opacity={layers.opacity / 100}
              />
            ) : null}
            {mode === "fixture" ? (
              <Badge variant="fixture" className="absolute top-3 left-3">
                Synthetic fixture
              </Badge>
            ) : null}
          </div>
          <figcaption className="text-muted-foreground flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="truncate font-mono">{selected.name}</span>
            <span className="font-mono">
              {selected.width}×{selected.height}px
            </span>
          </figcaption>
        </figure>

        <LayerControls
          value={layers}
          onChange={setLayers}
          disabled={!hasResults}
          disabledReason="Layers become available when this image has analysis results."
        />

        {images.length > 1 ? (
          <div role="group" aria-label="Choose image" className="flex gap-3 overflow-x-auto pb-1">
            {images.map((img, i) => {
              const isSelected = img.id === selected.id;
              return (
                <button
                  key={img.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(img.id);
                    setActiveFinding(null);
                  }}
                  aria-pressed={isSelected}
                  aria-label={`Show image ${i + 1}: ${img.name}`}
                  className={cn(
                    "focus-visible:ring-ring relative h-16 w-24 shrink-0 overflow-hidden rounded-lg border-2 outline-none focus-visible:ring-2",
                    isSelected
                      ? "border-highlight"
                      : "border-transparent opacity-70 hover:opacity-100",
                  )}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={img.src} alt="" className="size-full object-cover" />
                  <span className="absolute right-1 bottom-1 rounded bg-black/70 px-1 font-mono text-[10px] text-white">
                    {i + 1}
                  </span>
                </button>
              );
            })}
          </div>
        ) : null}
      </div>

      <aside className="flex min-w-0 flex-col gap-4" aria-label="Analysis results">
        <section className="bg-card rounded-xl border p-4" aria-labelledby="stage-summary-title">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 id="stage-summary-title" className="text-sm font-semibold">
              Pipeline status for this image
            </h3>
            {mode === "fixture" ? <Badge variant="fixture">Fixture</Badge> : null}
          </div>
          <dl className="divide-y">
            {summarize(analysis).map((s) => (
              <div key={s.label} className="flex items-center justify-between gap-3 py-2 text-sm">
                <dt className="text-muted-foreground">{s.label}</dt>
                <dd className="text-right">{s.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        {!analysis ? (
          <EmptyState
            compact
            icon={Ban}
            title={unavailableTitle}
            description={unavailableDescription}
          />
        ) : analysis.status !== "processed" ? (
          <EmptyState
            compact
            icon={Ban}
            title={
              analysis.status === "failed" ? "Analysis failed for this image" : "Analysis pending"
            }
            description={
              analysis.errorCode
                ? `Error code: ${analysis.errorCode}. No results are shown for this image.`
                : "Results will appear when processing completes."
            }
          />
        ) : analysis.findings.length === 0 ? (
          <EmptyState
            compact
            icon={Crosshair}
            title="No damage detected by the model"
            description="This does not mean the vehicle is undamaged. It means the damage model found nothing above its confidence threshold in this image."
          />
        ) : (
          <section aria-labelledby="findings-title" className="flex flex-col gap-3">
            <h3 id="findings-title" className="text-sm font-semibold">
              Findings ({analysis.findings.length})
            </h3>
            {analysis.findings.map((f, i) => (
              <FindingCard
                key={i}
                index={i}
                finding={f}
                parts={analysis.parts}
                active={activeFinding === i}
                onSelect={() => setActiveFinding(activeFinding === i ? null : i)}
              />
            ))}
          </section>
        )}
      </aside>
    </div>
  );
}
