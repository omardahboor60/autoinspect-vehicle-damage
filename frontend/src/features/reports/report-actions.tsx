"use client";

import { Download, FileText, LoaderCircle } from "lucide-react";
import * as React from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { ErrorState } from "@/components/feedback/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/features/inspections/messages";
import { apiBlob, errorMessage } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { Report } from "@/lib/api/schemas";
import { useApi } from "@/lib/api/use-api";

const FINISHED = ["completed", "partially_completed"];

async function savePdf(report: Report) {
  const url = URL.createObjectURL(await apiBlob(report.pdf_url));
  const link = document.createElement("a");
  link.href = url;
  link.download = `autoinspect-report-${report.inspection_id.slice(0, 8)}-v${report.version}.pdf`;
  link.click();
  // The browser needs the address until the download has started.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function ReportActions({ inspectionId }: { inspectionId: string }) {
  const inspection = useApi((signal) => api.inspection(inspectionId, signal), [inspectionId]);
  const reports = useApi((signal) => api.reports(inspectionId, signal), [inspectionId]);
  const [busy, setBusy] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const run = async (key: string, action: () => Promise<void>, fallback: string) => {
    setBusy(key);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(errorMessage(err, fallback));
    } finally {
      setBusy(null);
    }
  };
  const create = () =>
    run(
      "create",
      async () => {
        await api.createReport(inspectionId);
        reports.reload();
      },
      "The report could not be created.",
    );

  const failed =
    inspection.status === "error"
      ? inspection.error
      : reports.status === "error"
        ? reports.error
        : null;
  if (failed) {
    const missing = failed.status === 404 || failed.status === 422;
    return (
      <ErrorState
        title={missing ? "Inspection not found" : "Could not load the reports"}
        description={
          missing
            ? "This inspection does not exist or is not available to your account."
            : failed.message
        }
        onRetry={
          missing
            ? undefined
            : () => {
                inspection.reload();
                reports.reload();
              }
        }
      />
    );
  }
  if (!inspection.data || !reports.data) {
    return <Skeleton className="h-48 w-full" role="status" aria-label="Loading reports" />;
  }

  const ready = FINISHED.includes(inspection.data.latest_run_status ?? "");
  return (
    <Card>
      <CardHeader className="flex-row flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <CardTitle as="h2">Reports</CardTitle>
          <CardDescription>
            {ready
              ? "A new version is made only when the results or details have changed."
              : "A report can be created after an analysis has finished."}
          </CardDescription>
        </div>
        <Button onClick={() => void create()} disabled={!ready || busy !== null}>
          {busy === "create" ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <FileText aria-hidden="true" />
          )}
          Create report
        </Button>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {error ? (
          <p role="alert" className="text-destructive text-sm font-medium">
            {error}
          </p>
        ) : null}
        {reports.data.items.length === 0 ? (
          <EmptyState
            compact
            icon={FileText}
            title="No reports yet"
            description="Nothing has been generated for this inspection."
          />
        ) : (
          <ul className="flex flex-col divide-y" aria-label="Reports">
            {reports.data.items.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-medium">Version {r.version}</p>
                  <p className="text-muted-foreground text-xs">{formatDateTime(r.generated_at)}</p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={busy !== null}
                  aria-label={`Download PDF, version ${r.version}`}
                  onClick={() =>
                    void run(r.id, () => savePdf(r), "The PDF could not be downloaded.")
                  }
                >
                  {busy === r.id ? (
                    <LoaderCircle aria-hidden="true" className="animate-spin" />
                  ) : (
                    <Download aria-hidden="true" />
                  )}
                  Download PDF
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
