import { ArrowRight, GraduationCap } from "lucide-react";
import Link from "next/link";

import { Container, SectionHeading } from "@/components/layout/container";
import { Reveal } from "@/components/motion/reveal";
import { Button } from "@/components/ui/button";
import { project } from "@/lib/site-config";

const facts = [
  { label: "University", value: project.university },
  { label: "Faculty", value: project.faculty },
  { label: "Team", value: project.team.map((m) => m.name).join(" · ") },
  { label: "Supervisor", value: project.supervisor },
];

export function ResearchBackground() {
  return (
    <section aria-labelledby="research-title" className="border-t bg-[#0a0f1c] py-20 sm:py-24">
      <Container className="grid items-start gap-12 lg:grid-cols-2 lg:gap-16">
        <div className="flex flex-col gap-6">
          <SectionHeading
            id="research-title"
            eyebrow="Research background"
            title="An academic graduation project"
            description={
              <>
                AutoInspect AI is the graduation project <em>{project.academicTitle}</em>, developed
                at {project.university} in {project.country}.
              </>
            }
          />
          <p className="text-muted-foreground text-sm leading-relaxed sm:text-base">
            Earlier studies addressed damage detection, severity estimation or repair-cost
            prediction mostly in isolation. This project studies whether these stages can be
            connected into one interpretable pipeline that links which part is affected, what damage
            is present, where it is, how severe it is, and what it may cost to repair.
          </p>
          <div>
            <Button asChild variant="secondary">
              <Link href="/research">
                Read the research overview
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
          </div>
        </div>

        <Reveal>
          <div className="bg-card overflow-hidden rounded-2xl border">
            <div className="flex items-center gap-3 border-b p-5">
              <GraduationCap aria-hidden="true" className="text-highlight size-5" />
              <span className="text-sm font-medium">{project.degree}</span>
            </div>
            <dl className="grid sm:grid-cols-2">
              {facts.map((f, i) => (
                <div
                  key={f.label}
                  className={
                    "flex flex-col gap-1 p-5 " +
                    (i < 2 ? "border-b " : "") +
                    (i % 2 === 0 ? "sm:border-r" : "")
                  }
                >
                  <dt className="text-muted-foreground text-xs tracking-wide uppercase">
                    {f.label}
                  </dt>
                  <dd className="text-sm font-medium">{f.value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </Reveal>
      </Container>
    </section>
  );
}
