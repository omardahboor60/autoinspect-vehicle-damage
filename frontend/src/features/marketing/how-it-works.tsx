import { Container, SectionHeading } from "@/components/layout/container";
import { PipelineTimeline } from "@/components/pipeline/pipeline-timeline";
import { Reveal } from "@/components/motion/reveal";

const principles = [
  {
    title: "Two independent models",
    body: "Vehicle parts and vehicle damage are segmented by separate models trained on separate datasets, then combined.",
  },
  {
    title: "Uncertainty is reported, not hidden",
    body: "If damage cannot be reliably linked to a part, it is marked as unassigned instead of being forced into a guess.",
  },
  {
    title: "Each stage is evaluated",
    body: "Every stage is measured on its own and as part of the full pipeline, so errors that carry over between stages can be studied.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" aria-labelledby="how-title" className="border-t py-20 sm:py-24">
      <Container className="grid gap-12 lg:grid-cols-[0.85fr_1.15fr] lg:gap-16">
        <div className="flex flex-col gap-8 lg:sticky lg:top-24 lg:self-start">
          <SectionHeading
            id="how-title"
            eyebrow="How it works"
            title="From photograph to structured assessment"
            description="The research proposes a seven-stage pipeline. Each stage adds structure to what the previous stage produced."
          />
          <ul className="flex flex-col gap-4">
            {principles.map((p, i) => (
              <Reveal
                as="li"
                key={p.title}
                delay={i * 0.05}
                className="border-primary/50 border-l-2 pl-4"
              >
                <p className="text-sm font-semibold">{p.title}</p>
                <p className="text-muted-foreground mt-1 text-sm leading-relaxed">{p.body}</p>
              </Reveal>
            ))}
          </ul>
        </div>
        <PipelineTimeline />
      </Container>
    </section>
  );
}
