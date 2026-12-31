import { Check, X } from "lucide-react";

import { Container, SectionHeading } from "@/components/layout/container";
import { Notice } from "@/components/feedback/notice";
import { inScope, outOfScope } from "@/features/research/content";

export function Limitations() {
  return (
    <section id="limitations" aria-labelledby="limits-title" className="border-t py-20 sm:py-24">
      <Container className="flex flex-col gap-10">
        <SectionHeading
          id="limits-title"
          eyebrow="Scope & limitations"
          title="What AutoInspect AI does, and does not, do"
          description="The system is intended for preliminary assessment and decision support. It does not replace qualified inspectors, repair professionals or insurance assessors."
        />

        <div className="grid gap-4 md:grid-cols-2">
          <div className="bg-card rounded-2xl border p-6">
            <h3 className="text-base font-semibold">In scope</h3>
            <ul className="mt-4 flex flex-col gap-3">
              {inScope.map((item) => (
                <li key={item} className="text-muted-foreground flex gap-3 text-sm">
                  <Check aria-hidden="true" className="text-success mt-0.5 size-4 shrink-0" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
          <div className="bg-card rounded-2xl border p-6">
            <h3 className="text-base font-semibold">Out of scope</h3>
            <ul className="mt-4 flex flex-col gap-3">
              {outOfScope.map((item) => (
                <li key={item} className="text-muted-foreground flex gap-3 text-sm">
                  <X aria-hidden="true" className="text-destructive mt-0.5 size-4 shrink-0" />
                  {item}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <Notice tone="warning" title="Repair costs will be estimates, not quotations">
          Future cost outputs will be AI-supported estimates. Actual repair costs depend on
          location, labour rates, parts prices, vehicle specification, workshop policy and the
          repair method a professional chooses. Performance may also vary with lighting,
          reflections, viewing angle, occlusion and image quality.
        </Notice>
      </Container>
    </section>
  );
}
