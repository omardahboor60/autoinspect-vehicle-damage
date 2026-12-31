"use client";

import {
  ArrowRight,
  CircleCheck,
  CircleDashed,
  CircleX,
  FilePlus2,
  FileSearch,
  Images,
  LoaderCircle,
  ScanSearch,
} from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/feedback/empty-state";
import { ErrorState } from "@/components/feedback/error-state";
import { StatCard } from "@/components/feedback/stat-card";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { PrivateImage } from "@/features/inspections/components/private-image";
import { formatDateTime, vehicleLabel } from "@/features/inspections/messages";
import { api } from "@/lib/api/endpoints";
import { useApi } from "@/lib/api/use-api";

/** Real counts from GET /inspections/stats. `null` (no data) is shown while loading or on error. */
export function DashboardStats() {
  const stats = useApi((signal) => api.inspectionStats(signal), []);
  const s = stats.status === "success" ? stats.data : null;
  const hint = stats.status === "error" ? "Could not load statistics" : "Loading…";
  return (
    <section aria-labelledby="stats-title">
      <h2 id="stats-title" className="sr-only">
        Statistics
      </h2>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" data-testid="dashboard-stats">
        <StatCard icon={FileSearch} label="Inspections" value={s?.total ?? null} emptyHint={hint} />
        <StatCard icon={CircleDashed} label="Drafts" value={s?.draft ?? null} emptyHint={hint} />
        <StatCard icon={CircleCheck} label="Ready" value={s?.ready ?? null} emptyHint={hint} />
        <StatCard icon={Images} label="Photos stored" value={s?.images ?? null} emptyHint={hint} />
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-3" data-testid="dashboard-analyses">
        <StatCard
          icon={LoaderCircle}
          label="Analyses in progress"
          value={s?.analyses_in_progress ?? null}
          emptyHint={hint}
        />
        <StatCard
          icon={ScanSearch}
          label="Analyses completed"
          value={s?.analyses_completed ?? null}
          emptyHint={hint}
        />
        <StatCard
          icon={CircleX}
          label="Analyses failed"
          value={s?.analyses_failed ?? null}
          emptyHint={hint}
        />
      </div>
    </section>
  );
}

export function RecentInspections() {
  const recent = useApi((signal) => api.inspections({ pageSize: 5 }, signal), []);

  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <CardTitle as="h2">Recent inspections</CardTitle>
          <CardDescription>Your five most recently created inspections.</CardDescription>
        </div>
        <Button asChild variant="ghost" size="sm">
          <Link href="/inspections">
            View all
            <ArrowRight aria-hidden="true" />
          </Link>
        </Button>
      </CardHeader>
      <CardContent>
        {recent.status === "error" && !recent.data ? (
          <ErrorState
            title="Could not load inspections"
            description={recent.error.message}
            onRetry={recent.reload}
          />
        ) : !recent.data ? (
          <div className="flex flex-col gap-3" aria-hidden="true">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-16 w-full" />
            ))}
          </div>
        ) : recent.data.items.length === 0 ? (
          <EmptyState
            icon={FileSearch}
            title="No inspections yet"
            description="Start by creating an inspection and adding photographs of the vehicle's exterior."
            action={
              <Button asChild variant="secondary">
                <Link href="/inspections/new">
                  <FilePlus2 aria-hidden="true" />
                  Create inspection
                </Link>
              </Button>
            }
          />
        ) : (
          <ul className="flex flex-col divide-y" aria-label="Recent inspections">
            {recent.data.items.map((item) => (
              <li key={item.id}>
                <Link
                  href={`/inspections/${item.id}`}
                  className="focus-visible:ring-ring flex items-center gap-4 rounded-lg px-2 py-3 transition-colors outline-none hover:bg-white/[0.03] focus-visible:ring-2"
                >
                  <PrivateImage
                    path={item.cover_thumbnail_url}
                    alt=""
                    className="size-12 shrink-0 rounded-md border"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{item.title}</p>
                    <p className="text-muted-foreground truncate text-xs">
                      {vehicleLabel(item.vehicle)} · {item.image_count} photo
                      {item.image_count === 1 ? "" : "s"} · {formatDateTime(item.created_at)}
                    </p>
                  </div>
                  <StatusBadge status={item.status === "ready" ? "ready" : "draft"} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
