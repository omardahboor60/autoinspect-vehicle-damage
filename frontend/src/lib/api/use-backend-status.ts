"use client";

import * as React from "react";

import { isApiError } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { SystemStatus } from "@/lib/api/schemas";

export type BackendStatusState =
  | { kind: "checking" }
  | { kind: "online"; status: SystemStatus; checkedAt: number }
  | { kind: "offline"; message: string; checkedAt: number };

// Small external store so every subscriber (header pill, dashboard card) shares one request
// and always renders the same, current state.
const INITIAL: BackendStatusState = { kind: "checking" };
const STALE_AFTER_MS = 30_000;
let current: BackendStatusState = INITIAL;
let inflight: Promise<void> | null = null;
const listeners = new Set<() => void>();

function publish(next: BackendStatusState) {
  current = next;
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

const getSnapshot = () => current;
const getServerSnapshot = () => INITIAL;

function check(force = false): Promise<void> {
  if (inflight) return inflight;
  if (!force && current.kind !== "checking" && Date.now() - current.checkedAt < STALE_AFTER_MS) {
    return Promise.resolve();
  }
  inflight = api
    .systemStatus()
    .then((status) => publish({ kind: "online", status, checkedAt: Date.now() }))
    .catch((error: unknown) =>
      publish({
        kind: "offline",
        message: isApiError(error) ? error.message : "The backend could not be reached.",
        checkedAt: Date.now(),
      }),
    )
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

/** Live backend connectivity, read from GET /api/v1/system/status. */
export function useBackendStatus() {
  const state = React.useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

  React.useEffect(() => {
    void check();
  }, []);

  const refresh = React.useCallback(() => {
    if (inflight) return;
    publish({ kind: "checking" });
    void check(true);
  }, []);

  return { state, refresh };
}
