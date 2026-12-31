"use client";

import * as React from "react";

import { ErrorState } from "@/components/feedback/error-state";

export default function RootError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  React.useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main id="main-content" className="mx-auto flex min-h-dvh max-w-lg items-center px-4">
      <ErrorState className="w-full" onRetry={reset} digest={error.digest} />
    </main>
  );
}
