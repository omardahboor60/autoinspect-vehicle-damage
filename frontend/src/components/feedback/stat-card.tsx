import type { LucideIcon } from "lucide-react";

import { Card } from "@/components/ui/card";

interface StatCardProps {
  icon: LucideIcon;
  label: string;
  /** `null` renders an explicit "no data" state. Never pass invented numbers. */
  value: number | null;
  emptyHint?: string;
}

export function StatCard({
  icon: Icon,
  label,
  value,
  emptyHint = "No data source connected",
}: StatCardProps) {
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex items-center justify-between">
        <p className="text-muted-foreground text-sm">{label}</p>
        <Icon aria-hidden="true" className="text-muted-foreground size-4" />
      </div>
      {value === null ? (
        <div>
          <p
            className="font-display text-muted-foreground/60 text-3xl font-semibold"
            aria-label="No data"
          >
            —
          </p>
          <p className="text-muted-foreground mt-1 text-xs">{emptyHint}</p>
        </div>
      ) : (
        <p className="font-display text-3xl font-semibold">{value.toLocaleString()}</p>
      )}
    </Card>
  );
}
