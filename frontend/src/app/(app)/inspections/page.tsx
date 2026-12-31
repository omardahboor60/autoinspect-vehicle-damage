import { FilePlus2 } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { InspectionsList } from "@/features/inspections/components/inspections-list";

export const metadata: Metadata = { title: "Inspections" };

export default function InspectionsPage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Inspections"
        description="Your inspection history. Search, filter by status and open an inspection to see its photos."
        actions={
          <Button asChild>
            <Link href="/inspections/new">
              <FilePlus2 aria-hidden="true" />
              New inspection
            </Link>
          </Button>
        }
      />
      {/* The list keeps its page, search and filter in the URL, which needs a Suspense boundary. */}
      <Suspense fallback={null}>
        <InspectionsList />
      </Suspense>
    </div>
  );
}
