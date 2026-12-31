import type { Metadata } from "next";

import { InspectionDetail } from "@/features/inspections/components/inspection-detail";

export const metadata: Metadata = { title: "Inspection" };

export default async function InspectionPage({
  params,
  searchParams,
}: PageProps<"/inspections/[id]">) {
  const { id } = await params;
  const { saved } = await searchParams;
  return <InspectionDetail id={id} justSaved={saved === "1"} />;
}
