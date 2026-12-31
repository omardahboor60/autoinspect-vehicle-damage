"use client";

import { CircleCheck, RefreshCw, ServerOff, TriangleAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE_URL } from "@/lib/api/config";
import type { SystemStatus } from "@/lib/api/schemas";
import { useBackendStatus } from "@/lib/api/use-backend-status";
import { cn } from "@/lib/utils";

function isHealthy(status: SystemStatus) {
  return status.database.reachable && status.database.up_to_date && status.storage.writable;
}

/** Compact header indicator. */
export function BackendStatusPill({ className }: { className?: string }) {
  const { state } = useBackendStatus();

  let dot = "bg-muted-foreground";
  let text = "Checking backend…";
  if (state.kind === "online") {
    const healthy = isHealthy(state.status);
    dot = healthy ? "bg-success" : "bg-warning";
    text = healthy ? "Backend connected" : "Backend connected · setup incomplete";
  } else if (state.kind === "offline") {
    dot = "bg-highlight";
    text = "Preview mode · backend not reachable";
  }

  return (
    <span
      role="status"
      aria-live="polite"
      className={cn(
        "border-highlight/25 bg-highlight/[0.06] items-center gap-2 rounded-full border px-3 py-1 text-xs text-cyan-200",
        className,
      )}
    >
      <span className={cn("size-1.5 rounded-full", dot)} aria-hidden="true" />
      {text}
    </span>
  );
}

function Row({ label, ok, value }: { label: string; ok: boolean; value: string }) {
  return (
    <div className="flex items-center justify-between gap-3 py-2 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-1.5 font-medium">
        {ok ? (
          <CircleCheck aria-hidden="true" className="text-success size-4" />
        ) : (
          <TriangleAlert aria-hidden="true" className="text-warning size-4" />
        )}
        {value}
      </dd>
    </div>
  );
}

const featureLabels: Record<string, string> = {
  authentication: "Sign-in",
  inspection_management: "Saving inspections",
  image_upload: "Photo upload",
  automated_analysis: "Automated analysis",
  reports: "PDF reports",
};

const stateLabels: Record<string, string> = {
  available: "Available",
  not_implemented: "Not available yet",
  internal_only: "Internal only",
  unavailable: "Unavailable",
};

/** Dashboard card describing the live backend connection and what it does not do yet. */
export function BackendStatusCard() {
  const { state, refresh } = useBackendStatus();

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <CardTitle as="h2">Backend connection</CardTitle>
          <CardDescription>
            Live status from <span className="font-mono text-xs">{API_BASE_URL}</span>
          </CardDescription>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={refresh}
          disabled={state.kind === "checking"}
          aria-label="Recheck backend connection"
        >
          <RefreshCw
            aria-hidden="true"
            className={state.kind === "checking" ? "animate-spin" : undefined}
          />
          Recheck
        </Button>
      </CardHeader>
      <CardContent aria-live="polite">
        {state.kind === "checking" ? (
          <p className="text-muted-foreground text-sm">Checking the backend…</p>
        ) : state.kind === "offline" ? (
          <div className="flex items-start gap-3">
            <ServerOff aria-hidden="true" className="text-muted-foreground mt-0.5 size-5" />
            <div className="text-sm">
              <p className="font-medium">Backend not reachable</p>
              <p className="text-muted-foreground mt-1">
                {state.message} The interface keeps working in preview mode. Start the backend with{" "}
                <span className="font-mono text-xs">python -m app.cli serve</span> in the{" "}
                <span className="font-mono text-xs">backend</span> folder.
              </p>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            <dl className="divide-border divide-y">
              <Row
                label="API"
                ok
                value={`v${state.status.version} · ${state.status.environment}`}
              />
              <Row
                label="Database"
                ok={state.status.database.reachable && state.status.database.up_to_date}
                value={
                  !state.status.database.reachable
                    ? "Not initialised"
                    : state.status.database.up_to_date
                      ? `${state.status.database.dialect} · schema current`
                      : "Migrations pending"
                }
              />
              <Row
                label="Image storage"
                ok={state.status.storage.writable}
                value={state.status.storage.writable ? "Writable" : "Not writable"}
              />
            </dl>
            <ul className="flex flex-wrap gap-2" aria-label="Feature availability">
              {state.status.features
                .filter((f) => f.key in featureLabels)
                .map((f) => (
                  <li key={f.key}>
                    <Badge variant={f.state === "available" ? "success" : "neutral"}>
                      {featureLabels[f.key]}: {stateLabels[f.state] ?? f.state}
                    </Badge>
                  </li>
                ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
