"use client";

import type * as React from "react";

import { useBackendStatus } from "@/lib/api/use-backend-status";

/** True only when the backend reports trained, active models. */
export function useAnalysisAvailable(): boolean {
  const { state } = useBackendStatus();
  return (
    state.kind === "online" &&
    state.status.features.some((f) => f.key === "automated_analysis" && f.state === "available")
  );
}

/** Notices about missing analysis; they disappear once the backend offers it. */
export function WhenAnalysisUnavailable({ children }: { children: React.ReactNode }) {
  return useAnalysisAvailable() ? null : children;
}
