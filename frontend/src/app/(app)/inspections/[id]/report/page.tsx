import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ReportActions } from "@/features/reports/report-actions";
import { outOfScope } from "@/features/research/content";

export const metadata: Metadata = { title: "Inspection report" };

/** Sections of the PDF (backend/app/services/report_pdf.py). */
const reportSections = [
  { title: "Inspection", body: "Vehicle details, dates and the number of photos analysed." },
  { title: "Summary", body: "The damages found in each photo and the parts they lie on." },
  {
    title: "Result of each photo",
    body: "The photo with numbered damages, and a table with type, part, damaged share and estimated severity. Repair cost is added once it is available.",
  },
  { title: "Limitations", body: "What the report covers and what it does not." },
  {
    title: "Models and settings",
    body: "Exact model versions and settings used, for traceability.",
  },
];

export default async function ReportPage({ params }: PageProps<"/inspections/[id]/report">) {
  const { id } = await params;

  return (
    <div className="flex flex-col gap-6">
      <Button asChild variant="ghost" size="sm" className="self-start">
        <Link href={`/inspections/${encodeURIComponent(id)}`}>
          <ArrowLeft aria-hidden="true" />
          Back to inspection
        </Link>
      </Button>

      <PageHeader
        title="Inspection report"
        description="A structured report is a fixed snapshot of one completed analysis. It is downloaded as a PDF."
      />

      <ReportActions inspectionId={id} />

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle as="h2">Report contents</CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="flex flex-col divide-y">
              {reportSections.map((s, i) => (
                <li key={s.title} className="flex items-start justify-between gap-4 py-3.5">
                  <div>
                    <p className="text-sm font-medium">
                      <span className="text-muted-foreground mr-2 font-mono text-xs">{i + 1}.</span>
                      {s.title}
                    </p>
                    <p className="text-muted-foreground mt-0.5 text-sm">{s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h2">Limitations &amp; disclaimers</CardTitle>
          </CardHeader>
          <CardContent className="text-muted-foreground flex flex-col gap-3 text-sm">
            <p>Every report includes this statement:</p>
            <blockquote className="border-highlight/60 text-foreground/90 rounded-lg border-l-2 bg-white/[0.02] p-3">
              This report is a preliminary, AI-supported assessment of visible exterior damage. It
              is not a professional inspection, a repair quotation or an insurance decision.
            </blockquote>
            <p>Not assessed by AutoInspect AI:</p>
            <ul className="list-disc space-y-1 pl-5">
              {outOfScope.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
