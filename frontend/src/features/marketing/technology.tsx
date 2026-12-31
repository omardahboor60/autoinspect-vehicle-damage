import type { LucideIcon } from "lucide-react";
import { Brain, Calculator, Camera, FileText, Layers } from "lucide-react";

import { Container, SectionHeading } from "@/components/layout/container";
import { Reveal } from "@/components/motion/reveal";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface TechItem {
  icon: LucideIcon;
  title: string;
  body: string;
  role: string;
}

const technologies: TechItem[] = [
  {
    icon: Camera,
    title: "Computer Vision",
    body: "Extracts visual information from vehicle photographs: where components are, and where the surface differs from its normal appearance.",
    role: "Foundation for every image-based stage.",
  },
  {
    icon: Brain,
    title: "Deep Learning",
    body: "Neural networks learn the visual patterns of parts and of damage such as dents, scratches, cracks and broken glass directly from annotated data.",
    role: "Architectures are selected experimentally.",
  },
  {
    icon: Layers,
    title: "Image Segmentation",
    body: "Pixel-level masks follow the true outline of a part or a damaged region, rather than a rough rectangle, so overlap and extent can be measured.",
    role: "Used for both vehicle parts and damage instances.",
  },
  {
    icon: Calculator,
    title: "Machine Learning Regression",
    body: "A regression model will estimate a preliminary repair cost from structured features: affected part, damage type, severity and repair action where available.",
    role: "XGBoost is a candidate, to be compared with baselines.",
  },
  {
    icon: FileText,
    title: "Structured Reporting",
    body: "Results are organised per image and per damage, with explicit statuses whenever a result is missing or uncertain.",
    role: "Reports contain validated results only.",
  },
];

export function Technology() {
  return (
    <section
      id="technology"
      aria-labelledby="tech-title"
      className="border-t bg-[#0a0f1c] py-20 sm:py-24"
    >
      <Container className="flex flex-col gap-12">
        <SectionHeading
          id="tech-title"
          eyebrow="Technology"
          title="The proposed technical approach"
          description="AutoInspect AI combines established techniques into one connected pipeline. The specific models will be chosen through experiments."
        />

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {technologies.map((t, i) => {
            const Icon = t.icon;
            return (
              <Reveal key={t.title} delay={i * 0.05}>
                <Card className="hover:border-border-strong h-full transition-colors">
                  <CardHeader>
                    <div className="border-primary/30 bg-primary/10 mb-2 flex size-10 items-center justify-center rounded-lg border text-blue-300">
                      <Icon aria-hidden="true" className="size-5" />
                    </div>
                    <CardTitle>{t.title}</CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-3">
                    <p className="text-muted-foreground text-sm leading-relaxed">{t.body}</p>
                    <p className="text-highlight/90 font-mono text-xs">{t.role}</p>
                  </CardContent>
                </Card>
              </Reveal>
            );
          })}

          <Reveal delay={0.25}>
            <Card className="border-highlight/25 from-highlight/[0.06] to-card h-full bg-gradient-to-b">
              <CardHeader>
                <p className="text-highlight font-mono text-xs tracking-[0.14em] uppercase">
                  Severity measure
                </p>
                <CardTitle>Damage ratio</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <div
                  className="rounded-lg border bg-[#070c16] px-4 py-5 text-center font-mono text-sm sm:text-[15px]"
                  role="img"
                  aria-label="Damage ratio equals the area of damage intersected with the part, divided by the area of the part"
                >
                  <span aria-hidden="true">
                    Area(Damage ∩ Part)
                    <span className="bg-border-strong mx-auto my-2 block h-px w-48" />
                    Area(Part)
                  </span>
                </div>
                <p className="text-muted-foreground text-sm leading-relaxed">
                  Three people rated 60 damages, and the ratio alone did not reproduce their
                  ratings. Minor, Moderate or Severe is therefore estimated from the damage type,
                  and the ratio is shown next to it.
                </p>
              </CardContent>
            </Card>
          </Reveal>
        </div>

        <p className="text-muted-foreground text-sm">
          No accuracy or performance figures are reported here. Evaluation results will be published
          only after the models are trained and tested.
        </p>
      </Container>
    </section>
  );
}
