import type { Metadata } from "next";

import { WhenAnalysisUnavailable } from "@/components/feedback/analysis-availability";
import { Notice } from "@/components/feedback/notice";
import { PageHeader } from "@/components/layout/page-header";
import { NewInspectionForm } from "@/features/inspections/components/new-inspection-form";

export const metadata: Metadata = { title: "New inspection" };

export default function NewInspectionPage() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="New inspection"
        description="Describe the vehicle and add exterior photos. AutoInspect AI assesses visible exterior damage only."
      />
      <WhenAnalysisUnavailable>
        <Notice tone="preview" title="Automated analysis is not available yet">
          Your inspection and photos are saved privately to your account. Damage detection, severity
          and cost estimation will be enabled once trained and evaluated models are integrated; no
          results are generated until then.
        </Notice>
      </WhenAnalysisUnavailable>
      <NewInspectionForm />
    </div>
  );
}
