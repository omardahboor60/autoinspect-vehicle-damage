"use client";

import * as React from "react";

import { apiBlob } from "@/lib/api/client";

/**
 * Loads several private photos (by API path) as object URLs. Already-loaded paths are reused;
 * URLs for paths that disappear are revoked, and everything is revoked on unmount.
 */
export function usePrivateImages(paths: string[]) {
  const [urls, setUrls] = React.useState<Record<string, string>>({});
  const [failed, setFailed] = React.useState<Record<string, true>>({});
  const cache = React.useRef(new Map<string, string>());
  const key = paths.join("|");

  React.useEffect(() => {
    const wanted = new Set(paths);
    for (const [path, url] of cache.current) {
      if (!wanted.has(path)) {
        URL.revokeObjectURL(url);
        cache.current.delete(path);
      }
    }
    const controller = new AbortController();
    const missing = paths.filter((p) => !cache.current.has(p));
    setUrls(Object.fromEntries(cache.current));
    for (const path of missing) {
      apiBlob(path, controller.signal).then(
        (blob) => {
          if (controller.signal.aborted) return;
          const url = URL.createObjectURL(blob);
          cache.current.set(path, url);
          setUrls((prev) => ({ ...prev, [path]: url }));
        },
        () => {
          if (!controller.signal.aborted) setFailed((prev) => ({ ...prev, [path]: true }));
        },
      );
    }
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures `paths`
  }, [key]);

  React.useEffect(() => {
    const map = cache.current;
    return () => {
      for (const url of map.values()) URL.revokeObjectURL(url);
      map.clear();
    };
  }, []);

  return { urls, failed };
}
