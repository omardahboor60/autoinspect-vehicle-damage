import type { LucideIcon } from "lucide-react";
import {
  Ban,
  CircleCheck,
  CircleDashed,
  Clock,
  Hourglass,
  LoaderCircle,
  TriangleAlert,
} from "lucide-react";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import type { IntegrationState } from "@/lib/pipeline";

/**
 * Every lifecycle state from SYSTEM_ARCHITECTURE.md §9, plus integration states.
 * One component renders all status pills so wording and colour stay consistent.
 */
export type StatusKey =
  | "draft"
  | "ready"
  | "queued"
  | "processing"
  | "completed"
  | "partially_completed"
  | "failed"
  | "analysis_unavailable"
  | IntegrationState;

const statusMap: Record<
  StatusKey,
  { label: string; variant: NonNullable<BadgeProps["variant"]>; icon: LucideIcon; spin?: boolean }
> = {
  draft: { label: "Draft", variant: "neutral", icon: CircleDashed },
  ready: { label: "Ready", variant: "cyan", icon: CircleCheck },
  queued: { label: "Queued", variant: "default", icon: Clock },
  processing: { label: "Processing", variant: "default", icon: LoaderCircle, spin: true },
  completed: { label: "Completed", variant: "success", icon: CircleCheck },
  partially_completed: { label: "Partially completed", variant: "warning", icon: TriangleAlert },
  failed: { label: "Failed", variant: "danger", icon: TriangleAlert },
  analysis_unavailable: { label: "Analysis unavailable", variant: "neutral", icon: Ban },
  available: { label: "Available", variant: "success", icon: CircleCheck },
  not_trained: { label: "Model not trained", variant: "neutral", icon: Hourglass },
  not_calibrated: { label: "Not calibrated", variant: "warning", icon: Hourglass },
  data_pending: { label: "Data not collected", variant: "warning", icon: Hourglass },
};

interface StatusBadgeProps {
  status: StatusKey;
  /** Override the default label (e.g. a more specific integration label). */
  label?: string;
  className?: string;
}

export function StatusBadge({ status, label, className }: StatusBadgeProps) {
  const cfg = statusMap[status];
  const Icon = cfg.icon;
  return (
    <Badge variant={cfg.variant} className={className}>
      <Icon aria-hidden="true" className={cfg.spin ? "animate-spin" : undefined} />
      {label ?? cfg.label}
    </Badge>
  );
}
