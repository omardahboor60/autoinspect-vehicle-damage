import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { Container } from "@/components/layout/container";
import { Button } from "@/components/ui/button";

export function FinalCta() {
  return (
    <section aria-labelledby="cta-title" className="border-t py-20 sm:py-24">
      <Container>
        <div className="border-border-strong bg-card relative overflow-hidden rounded-2xl border px-6 py-12 text-center sm:px-12">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_bottom,rgb(37_99_235/0.16),transparent_65%)]"
          />
          <div className="relative mx-auto flex max-w-2xl flex-col items-center gap-5">
            <h2 id="cta-title" className="text-3xl font-semibold text-balance sm:text-4xl">
              Explore the inspection workflow
            </h2>
            <p className="text-muted-foreground">
              Try the upload interface and see how an inspection will be organised. Images stay in
              your browser and are not uploaded or analysed in this version.
            </p>
            <div className="flex flex-col gap-3 sm:flex-row">
              <Button asChild size="lg">
                <Link href="/inspections/new">
                  Start Inspection
                  <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="secondary">
                <Link href="/research">Read the research</Link>
              </Button>
            </div>
          </div>
        </div>
      </Container>
    </section>
  );
}
