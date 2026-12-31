import { FilePlus2 } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { WhenAnalysisUnavailable } from "@/components/feedback/analysis-availability";
import { BackendStatusCard } from "@/components/feedback/backend-status";
import { Notice } from "@/components/feedback/notice";
import { PageHeader } from "@/components/layout/page-header";
import { PipelineStatusList } from "@/components/pipeline/pipeline-status-list";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  DashboardStats,
  RecentInspections,
} from "@/features/inspections/components/dashboard-overview";

export const metadata: Metadata = { title: "Dashboard" };

const gettingStarted = [
  {
    title: "Create an inspection",
    body: "Add optional vehicle details and photos of the exterior.",
  },
  {
    title: "Capture clear views",
    body: "Use good lighting and cover the damaged areas from several angles.",
  },
  {
    title: "Review structured results",
    body: "Once trained models are active: damage per photo, and a PDF report.",
  },
];

export default function DashboardPage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Dashboard"
        description="Your inspections, their status and the current state of the analysis pipeline."
        actions={
          <Button asChild>
            <Link href="/inspections/new">
              <FilePlus2 aria-hidden="true" />
              New inspection
            </Link>
          </Button>
        }
      />

      <WhenAnalysisUnavailable>
        <Notice tone="preview" title="Automated damage analysis is not available yet">
          You can create inspections and store photos privately. No detections, severities or cost
          estimates are produced until trained models are integrated and evaluated.
        </Notice>
      </WhenAnalysisUnavailable>

      <DashboardStats />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <RecentInspections />

        <Card>
          <CardHeader>
            <CardTitle as="h2">AI pipeline status</CardTitle>
            <CardDescription>
              Current integration state of each stage. Stages are enabled only after they are
              trained or calibrated and evaluated.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <PipelineStatusList dense />
          </CardContent>
        </Card>
      </div>

      <BackendStatusCard />

      <section aria-labelledby="start-title" className="flex flex-col gap-4">
        <h2 id="start-title" className="text-lg font-semibold">
          Getting started
        </h2>
        <ol className="grid gap-4 md:grid-cols-3">
          {gettingStarted.map((s, i) => (
            <li key={s.title} className="bg-card rounded-xl border p-5">
              <span className="text-highlight font-mono text-xs">Step {i + 1}</span>
              <p className="mt-2 text-sm font-semibold">{s.title}</p>
              <p className="text-muted-foreground mt-1 text-sm">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
