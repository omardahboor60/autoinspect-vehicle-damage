import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { Notice } from "@/components/feedback/notice";
import { Logo } from "@/components/layout/logo";
import { Badge } from "@/components/ui/badge";

import { FixturePreview } from "./fixture-preview";

export const metadata: Metadata = {
  title: "Component preview: results viewer",
  robots: { index: false, follow: false },
};

const previewsEnabled =
  process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_ENABLE_DEV_PREVIEWS === "true";

/**
 * Isolated component preview for the results viewer, driven by SYNTHETIC fixtures.
 * Not linked from the application. Disabled in production unless explicitly enabled.
 */
export default function ViewerPreviewPage() {
  if (!previewsEnabled) notFound();

  return (
    <main
      id="main-content"
      className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Logo />
        <Badge variant="fixture">Synthetic fixture: component preview</Badge>
      </div>
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold">Results viewer: component preview</h1>
        <p className="text-muted-foreground text-sm">
          Developer page for checking overlays, layer controls and every result status.
        </p>
      </div>
      <Notice tone="warning" title="Synthetic data: not a vehicle, not a model output">
        Shapes, masks and statuses below are generated geometry. There is no model, so no confidence
        scores, severity categories or costs are shown. The damage ratio is calculated from the
        synthetic masks with the report&apos;s formula. This page is never used for user-uploaded
        images.
      </Notice>
      <FixturePreview />
    </main>
  );
}
