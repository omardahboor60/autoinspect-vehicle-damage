"use client";

import { StatusBadge } from "@/components/feedback/status-badge";
import { pipelineStages } from "@/lib/pipeline";
import { useBackendStatus } from "@/lib/api/use-backend-status";
import { cn } from "@/lib/utils";

/** Stage ids of lib/pipeline.ts and the keys of the backend status. */
const backendKeys: Record<string, string> = {
  "part-segmentation": "part_segmentation",
  "damage-segmentation": "damage_segmentation",
  association: "association",
  severity: "severity",
  cost: "repair_cost",
};

/**
 * State of every pipeline stage: from lib/pipeline.ts, or "in use" with the model version when the
 * backend reports the stage as available.
 */
export function PipelineStatusList({ className, dense }: { className?: string; dense?: boolean }) {
  const { state } = useBackendStatus();
  const live = state.kind === "online" ? state.status.pipeline : [];
  return (
    <ul className={cn("divide-border flex flex-col divide-y", className)}>
      {pipelineStages.map((stage) => {
        const Icon = stage.icon;
        const active = live.find(
          (s) => s.key === backendKeys[stage.id] && s.status === "available",
        );
        const version = active?.model_version;
        return (
          <li key={stage.id} className={cn("flex items-start gap-3", dense ? "py-2.5" : "py-3.5")}>
            <div className="bg-secondary text-muted-foreground mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg border">
              <Icon aria-hidden="true" className="size-4" />
            </div>
            <div className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-start sm:justify-between sm:gap-3">
              <div className="min-w-0">
                <p className="text-sm font-medium">
                  <span className="text-muted-foreground mr-1.5 font-mono text-xs">
                    {stage.step}.
                  </span>
                  {stage.title}
                </p>
                {!dense ? (
                  <p className="text-muted-foreground mt-0.5 text-xs">
                    {active?.detail ?? stage.integration.detail}
                  </p>
                ) : null}
              </div>
              <StatusBadge
                status={active ? "available" : stage.integration.state}
                label={
                  active
                    ? `In use${version ? ` · version ${version.version}` : ""}`
                    : stage.integration.label
                }
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
