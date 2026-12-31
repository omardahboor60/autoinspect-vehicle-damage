"use client";

import * as React from "react";

import { apiBlob } from "@/lib/api/client";

/**
 * Loads a private photo through the API client (cookie auth + one refresh on 401) and exposes
 * it as a short-lived object URL. The URL is revoked on unmount or when the source changes.
 */
export function usePrivateImage(path: string | null | undefined) {
  const [state, setState] = React.useState<{
    path: string | null;
    url: string | null;
    failed: boolean;
  }>({ path: null, url: null, failed: false });

  React.useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let objectUrl: string | null = null;
    apiBlob(path, controller.signal).then(
      (blob) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(blob);
        setState({ path, url: objectUrl, failed: false });
      },
      () => {
        if (!controller.signal.aborted) setState({ path, url: null, failed: true });
      },
    );
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);

  const current = path && state.path === path;
  return {
    url: current ? state.url : null,
    failed: current ? state.failed : false,
    loading: Boolean(path) && !current,
  };
}
