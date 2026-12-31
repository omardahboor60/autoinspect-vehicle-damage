"use client";

import * as React from "react";

import { ResultsViewer } from "@/features/results/components/results-viewer";
import { buildSyntheticFixture } from "@/features/results/fixtures/synthetic";

export function FixturePreview() {
  const fixture = React.useMemo(() => buildSyntheticFixture(), []);
  return <ResultsViewer images={fixture.images} analyses={fixture.analyses} mode="fixture" />;
}
