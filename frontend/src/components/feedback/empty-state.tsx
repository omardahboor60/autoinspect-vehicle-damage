import type { LucideIcon } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
  compact?: boolean;
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
  compact,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "border-border-strong flex flex-col items-center justify-center rounded-xl border border-dashed bg-white/[0.015] text-center",
        compact ? "gap-3 px-4 py-8" : "gap-4 px-6 py-12 sm:py-16",
        className,
      )}
    >
      <div className="border-border-strong bg-secondary text-highlight flex size-12 items-center justify-center rounded-xl border">
        <Icon aria-hidden="true" className="size-5" />
      </div>
      <div className="flex max-w-md flex-col gap-1.5">
        <h3 className="text-base font-semibold">{title}</h3>
        <div className="text-muted-foreground text-sm leading-relaxed">{description}</div>
      </div>
      {action ? <div className="mt-1 flex flex-wrap justify-center gap-3">{action}</div> : null}
    </div>
  );
}
