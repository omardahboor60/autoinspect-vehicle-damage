"use client";

import { RefreshCw, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ErrorStateProps {
  title?: string;
  description?: string;
  onRetry?: () => void;
  digest?: string;
  className?: string;
}

export function ErrorState({
  title = "Something went wrong",
  description = "An unexpected error occurred while rendering this page. No data was changed.",
  onRetry,
  digest,
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "border-destructive/25 bg-destructive/[0.05] flex flex-col items-center gap-4 rounded-xl border px-6 py-12 text-center",
        className,
      )}
    >
      <div className="border-destructive/30 bg-destructive/10 text-destructive flex size-12 items-center justify-center rounded-xl border">
        <TriangleAlert aria-hidden="true" className="size-5" />
      </div>
      <div className="flex max-w-md flex-col gap-1.5">
        <h2 className="text-base font-semibold">{title}</h2>
        <p className="text-muted-foreground text-sm">{description}</p>
        {digest ? (
          <p className="text-muted-foreground/70 font-mono text-xs">Reference: {digest}</p>
        ) : null}
      </div>
      {onRetry ? (
        <Button variant="secondary" onClick={onRetry}>
          <RefreshCw aria-hidden="true" />
          Try again
        </Button>
      ) : null}
    </div>
  );
}
