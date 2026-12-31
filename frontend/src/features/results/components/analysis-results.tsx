"use client";

import * as React from "react";

import { ErrorState } from "@/components/feedback/error-state";
import { Notice } from "@/components/feedback/notice";
import { StatusBadge } from "@/components/feedback/status-badge";
import { ResultsViewer } from "@/features/results/components/results-viewer";
import { toAnalyses } from "@/features/results/from-api";
import type { ViewerImage } from "@/features/results/types";
import { api } from "@/lib/api/endpoints";
import type { RunStatus } from "@/lib/api/schemas";
import { useApi } from "@/lib/api/use-api";

const POLL_MS = 4000;

export function isUnfinished(status: string | null): boolean {
  return status === "queued" || status === "processing";
}

function runMessage(status: RunStatus, errorCode: string | null): string | null {
  if (status === "queued") return "The analysis is waiting for the analysis worker.";
  if (status === "processing") return "The photos are being analysed. This page updates by itself.";
  if (status === "failed") return `The analysis failed (${errorCode ?? "unknown reason"}).`;
  if (errorCode === "association_not_calibrated")
    return "Damage is shown, but it is not linked to vehicle parts: the matching limits have not been chosen yet.";
  if (errorCode === "some_images_failed")
    return "Some photos could not be analysed. The others are complete.";
  return null;
}

/** Latest stored analysis. Asks again while the worker is busy and reports status changes. */
export function AnalysisResults({
  inspectionId,
  runStatus,
  images,
  onStatus,
}: {
  inspectionId: string;
  runStatus: RunStatus | null;
  images: ViewerImage[];
  onStatus: (status: RunStatus) => void;
}) {
  const resource = useApi(
    (signal) => (runStatus ? api.results(inspectionId, signal) : Promise.resolve(null)),
    [inspectionId, runStatus],
  );
  const { status: loadStatus, data, reload } = resource;
  const run = data?.run ?? null;

  const notify = React.useRef(onStatus);
  React.useLayoutEffect(() => {
    notify.current = onStatus;
  });
  React.useEffect(() => {
    if (loadStatus === "loading" || !run) return;
    if (run.status !== runStatus) notify.current(run.status);
    if (!isUnfinished(run.status)) return;
    const timer = setTimeout(reload, POLL_MS);
    return () => clearTimeout(timer);
  }, [loadStatus, run, runStatus, reload]);

  const analyses = React.useMemo(() => (data ? toAnalyses(data) : null), [data]);
  const message = run ? runMessage(run.status, run.error_code) : null;

  return (
    <div className="flex flex-col gap-4">
      {run ? (
        <div className="flex flex-wrap items-center gap-3">
          <StatusBadge status={run.status} />
          {data?.model_versions.map((m) => (
            <span key={m.task} className="text-muted-foreground font-mono text-xs">
              {m.name} {m.version}
            </span>
          ))}
        </div>
      ) : null}
      {message ? (
        <Notice tone={isUnfinished(run?.status ?? null) ? "info" : "warning"} title={message} />
      ) : null}
      {resource.status === "error" ? (
        <ErrorState
          title="Could not load the results"
          description={resource.error.message}
          onRetry={reload}
        />
      ) : null}
      <ResultsViewer
        images={images}
        analyses={analyses}
        unavailableTitle={run ? "No results for this photo" : "Not analysed"}
        unavailableDescription={
          run
            ? "This photo has no stored result in the latest analysis."
            : "No analysis has been run. No parts, damage, severity or cost results exist for these images."
        }
      />
    </div>
  );
}
