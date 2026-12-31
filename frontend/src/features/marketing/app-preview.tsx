import { Calculator, Gauge, Layers, Link2 } from "lucide-react";

import { Container, SectionHeading } from "@/components/layout/container";
import { Reveal } from "@/components/motion/reveal";
import { Badge } from "@/components/ui/badge";
import { VehicleWireframe } from "@/features/marketing/vehicle-wireframe";

const conceptRows = [
  { icon: Layers, label: "Affected part", value: "Shown after part segmentation" },
  { icon: Link2, label: "Association", value: "Assigned, ambiguous or unassigned" },
  { icon: Gauge, label: "Severity", value: "Minor, moderate or severe" },
  { icon: Calculator, label: "Estimated cost", value: "Pending cost model" },
];

/** Static interface concept of the results workspace. Contains no results. */
export function AppPreview() {
  return (
    <section id="preview" aria-labelledby="preview-title" className="border-t py-20 sm:py-24">
      <Container className="flex flex-col gap-12">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <SectionHeading
            id="preview-title"
            eyebrow="Application preview"
            title="A workspace built for inspection results"
            description="Each photo opens in a viewer with switchable part and damage layers, next to a card for every finding."
          />
          <Badge variant="neutral" className="self-start lg:self-auto">
            Interface concept, not real AI results
          </Badge>
        </div>

        <Reveal>
          <div className="border-border-strong overflow-hidden rounded-2xl border bg-[#0a1120] shadow-[0_40px_100px_-50px_rgb(34_211_238/0.25)]">
            <div className="flex items-center justify-between gap-3 border-b px-4 py-3 sm:px-5">
              <div className="flex min-w-0 items-center gap-3">
                <span className="truncate text-sm font-medium">Inspection workspace</span>
                <span className="text-muted-foreground hidden font-mono text-xs sm:inline">
                  image 1 of 3
                </span>
              </div>
              <Badge variant="neutral">Concept</Badge>
            </div>

            <div className="grid lg:grid-cols-[1.5fr_1fr]">
              <div className="flex flex-col gap-4 border-b p-4 sm:p-6 lg:border-r lg:border-b-0">
                <div className="bg-grid relative rounded-xl border bg-[#070c16] p-4 sm:p-8">
                  <VehicleWireframe idPrefix="preview" />
                </div>
                <div className="text-muted-foreground flex flex-wrap items-center gap-2 text-xs">
                  <span className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1">
                    <span className="bg-mask-part size-2 rounded-sm" aria-hidden="true" />
                    Part layer
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1">
                    <span className="bg-mask-damage size-2 rounded-sm" aria-hidden="true" />
                    Damage layer
                  </span>
                  <span>with opacity control and image thumbnails</span>
                </div>
              </div>

              <div className="flex flex-col gap-3 p-4 sm:p-6">
                <p className="text-sm font-semibold">Finding card</p>
                <ul className="bg-card/60 flex flex-col divide-y rounded-xl border">
                  {conceptRows.map(({ icon: Icon, label, value }) => (
                    <li key={label} className="flex items-center gap-3 px-4 py-3">
                      <Icon aria-hidden="true" className="text-muted-foreground size-4" />
                      <span className="text-sm">{label}</span>
                      <span className="text-muted-foreground ml-auto text-right text-xs">
                        {value}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="text-muted-foreground text-xs leading-relaxed">
                  Every value in the real workspace will come from a trained, versioned model.
                  Missing or uncertain results are shown as missing, never estimated.
                </p>
              </div>
            </div>
          </div>
        </Reveal>
      </Container>
    </section>
  );
}
