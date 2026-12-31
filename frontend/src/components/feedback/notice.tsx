import type { LucideIcon } from "lucide-react";
import { CircleAlert, Info, ShieldCheck, TriangleAlert } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

const tones = {
  info: {
    icon: Info,
    className: "border-primary/30 bg-primary/[0.08] [&_[data-icon]]:text-blue-300",
  },
  preview: {
    icon: CircleAlert,
    className: "border-highlight/25 bg-highlight/[0.06] [&_[data-icon]]:text-highlight",
  },
  warning: {
    icon: TriangleAlert,
    className: "border-warning/30 bg-warning/[0.07] [&_[data-icon]]:text-warning",
  },
  scope: {
    icon: ShieldCheck,
    className: "border-border-strong bg-white/[0.02] [&_[data-icon]]:text-muted-foreground",
  },
} satisfies Record<string, { icon: LucideIcon; className: string }>;

interface NoticeProps {
  tone?: keyof typeof tones;
  title: string;
  children?: React.ReactNode;
  className?: string;
  /** Use "status" for messages that appear after a user action. */
  role?: "status" | "note";
}

/** Inline callout for honest system-state messages (preview mode, disclaimers, etc.). */
export function Notice({ tone = "info", title, children, className, role = "note" }: NoticeProps) {
  const { icon: Icon, className: toneClass } = tones[tone];
  return (
    <div
      role={role}
      className={cn("flex gap-3 rounded-xl border p-4 text-sm", toneClass, className)}
    >
      <Icon data-icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-foreground font-medium">{title}</p>
        {children ? <div className="text-muted-foreground leading-relaxed">{children}</div> : null}
      </div>
    </div>
  );
}
