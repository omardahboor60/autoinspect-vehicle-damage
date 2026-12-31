"use client";

import * as React from "react";

import { ErrorState } from "@/components/feedback/error-state";

export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  React.useEffect(() => {
    console.error(error);
  }, [error]);

  return <ErrorState onRetry={reset} digest={error.digest} />;
}
