"use client";

import * as React from "react";

import { ApiError, isApiError } from "@/lib/api/client";

export type Resource<T> =
  | { status: "loading"; data?: T }
  | { status: "success"; data: T }
  | { status: "error"; error: ApiError; data?: T };

/**
 * Minimal data loader for client pages: aborts stale requests, keeps the previous data while
 * reloading, and exposes `reload`. Pages are remounted when the signed-in user changes, so no
 * user's data can survive into another user's view.
 */
export function useApi<T>(
  load: (signal: AbortSignal) => Promise<T>,
  deps: React.DependencyList,
): Resource<T> & { reload: () => void; setData: (data: T) => void } {
  const [state, setState] = React.useState<Resource<T>>({ status: "loading" });
  const [tick, setTick] = React.useState(0);
  // The latest loader is kept in a ref; requests are re-run only when `deps` change.
  const loadRef = React.useRef(load);
  React.useLayoutEffect(() => {
    loadRef.current = load;
  });
  const key = JSON.stringify(deps);

  React.useEffect(() => {
    const controller = new AbortController();
    // eslint-disable-next-line react-hooks/set-state-in-effect -- show loading for this request
    setState((prev) => ({ status: "loading", data: prev.data }));
    loadRef.current(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: "success", data });
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const apiError = isApiError(error)
          ? error
          : new ApiError("Something went wrong.", { code: "UNKNOWN" });
        setState((prev) => ({ status: "error", error: apiError, data: prev.data }));
      },
    );
    return () => controller.abort();
  }, [key, tick]);

  return {
    ...state,
    reload: React.useCallback(() => setTick((t) => t + 1), []),
    setData: React.useCallback((data: T) => setState({ status: "success", data }), []),
  };
}
