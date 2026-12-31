import type { Metadata } from "next";

import { Container } from "@/components/layout/container";
import { Notice } from "@/components/feedback/notice";
import { PipelineTimeline } from "@/components/pipeline/pipeline-timeline";
import { Badge } from "@/components/ui/badge";
import {
  contributions,
  datasets,
  evaluationPlan,
  inScope,
  limitations,
  objectives,
  outOfScope,
  overview,
  researchGap,
  researchProblem,
  researchQuestions,
  splitTable,
} from "@/features/research/content";
import { project } from "@/lib/site-config";

export const metadata: Metadata = {
  title: "Research",
  description: `${project.academicTitle}: research overview, objectives, AI pipeline, datasets and limitations of the AutoInspect AI graduation project at ${project.university}.`,
  alternates: { canonical: "/research" },
};

const toc = [
  { id: "overview", label: "Overview" },
  { id: "problem", label: "Research problem" },
  { id: "objectives", label: "Objectives" },
  { id: "pipeline", label: "AI pipeline" },
  { id: "datasets", label: "Datasets" },
  { id: "evaluation", label: "Evaluation plan" },
  { id: "contributions", label: "Expected contributions" },
  { id: "limitations", label: "Scope & limitations" },
];

function Section({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="flex flex-col gap-5 border-t pt-10">
      <h2 id={`${id}-title`} className="text-2xl font-semibold sm:text-[28px]">
        {title}
      </h2>
      {children}
    </section>
  );
}

const identity = [
  { label: "Project", value: project.name },
  { label: "University", value: project.university },
  { label: "Faculty", value: project.faculty },
  { label: "Degree", value: project.degree },
  { label: "Team", value: project.team.map((m) => m.name).join(", ") },
  { label: "Supervisor", value: project.supervisor },
];

export default function ResearchPage() {
  return (
    <>
      <header className="relative overflow-hidden border-b">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 -top-40 h-[420px] bg-[radial-gradient(ellipse_at_top,rgb(37_99_235/0.15),transparent_60%)]"
        />
        <Container className="relative flex flex-col gap-8 py-14 sm:py-20">
          <div className="flex flex-col gap-4">
            <Badge variant="cyan">Graduation project · {project.university}</Badge>
            <h1 className="max-w-4xl text-3xl leading-tight font-semibold text-balance sm:text-5xl">
              {project.academicTitle}
            </h1>
            <p className="text-muted-foreground max-w-3xl text-base leading-relaxed sm:text-lg">
              {overview}
            </p>
          </div>
          <dl className="bg-border grid gap-px overflow-hidden rounded-2xl border sm:grid-cols-2 lg:grid-cols-3">
            {identity.map((item) => (
              <div key={item.label} className="bg-card flex flex-col gap-1 p-5">
                <dt className="text-muted-foreground text-xs tracking-wide uppercase">
                  {item.label}
                </dt>
                <dd className="text-sm font-medium">{item.value}</dd>
              </div>
            ))}
          </dl>
        </Container>
      </header>

      <Container className="grid grid-cols-1 gap-12 py-14 lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-16">
        <nav aria-label="On this page" className="hidden lg:block">
          <div className="sticky top-24 flex flex-col gap-3">
            <p className="text-muted-foreground text-xs font-medium tracking-wide uppercase">
              On this page
            </p>
            <ul className="flex flex-col gap-1 border-l">
              {toc.map((item) => (
                <li key={item.id}>
                  <a
                    href={`#${item.id}`}
                    className="text-muted-foreground hover:border-highlight hover:text-foreground focus-visible:text-foreground -ml-px block border-l border-transparent py-1 pl-4 text-sm transition-colors outline-none"
                  >
                    {item.label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </nav>

        <div className="flex min-w-0 flex-col gap-12">
          <Notice tone="scope" title="Source and status">
            All information on this page comes from the project&apos;s research proposal (Chapters
            1–3). Models have not been trained yet, so no experimental results are reported.
          </Notice>

          <Section id="overview" title="Overview">
            <p className="text-muted-foreground leading-relaxed">
              The study treats vehicle assessment as a multi-stage AI pipeline: vehicle-part
              identification, damage detection and segmentation, damage-to-part association,
              severity estimation, repair-cost estimation and inspection reporting. It follows a
              quantitative, experimental research design: models are trained, validated and tested
              on defined datasets, evaluated individually, and then evaluated as a complete
              pipeline.
            </p>
          </Section>

          <Section id="problem" title="Research problem">
            <div className="flex flex-col gap-4">
              {researchProblem.map((p) => (
                <p key={p} className="text-muted-foreground leading-relaxed">
                  {p}
                </p>
              ))}
            </div>
            <div className="bg-card rounded-xl border p-5">
              <h3 className="text-sm font-semibold">Research gap</h3>
              <p className="text-muted-foreground mt-2 text-sm leading-relaxed">{researchGap}</p>
            </div>
          </Section>

          <Section id="objectives" title="Objectives">
            <ol className="flex flex-col gap-3">
              {objectives.map((o, i) => (
                <li key={o} className="bg-card flex gap-4 rounded-xl border p-4">
                  <span className="text-highlight font-mono text-sm">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  <span className="text-muted-foreground text-sm leading-relaxed">{o}</span>
                </li>
              ))}
            </ol>
            <div className="flex flex-col gap-3">
              <h3 className="text-base font-semibold">Research questions</h3>
              <ul className="grid gap-3 md:grid-cols-2">
                {researchQuestions.map((q, i) => (
                  <li
                    key={q}
                    className="text-muted-foreground rounded-xl border p-4 text-sm leading-relaxed"
                  >
                    <span className="text-foreground mr-2 font-mono text-xs">RQ{i + 1}</span>
                    {q}
                  </li>
                ))}
              </ul>
            </div>
          </Section>

          <Section id="pipeline" title="AI pipeline">
            <p className="text-muted-foreground leading-relaxed">
              Two independently trained segmentation models analyse each image. Their outputs are
              linked by spatial overlap, and the linked result supports severity and cost
              estimation.
            </p>
            <PipelineTimeline />
          </Section>

          <Section id="datasets" title="Datasets">
            <p className="text-muted-foreground leading-relaxed">
              Two public image datasets support different tasks and are not merged into one training
              set. A separate structured repair-cost dataset is being developed for the
              cost-estimation stage. Figures below are as reported in the research proposal.
            </p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {datasets.map((d) => (
                <article key={d.name} className="bg-card flex flex-col gap-4 rounded-xl border p-5">
                  <div className="flex flex-col gap-1">
                    <h3 className="text-base font-semibold">{d.name}</h3>
                    <p className="text-muted-foreground text-xs">{d.source}</p>
                  </div>
                  <Badge variant="default" className="shrink whitespace-normal">
                    {d.purpose}
                  </Badge>
                  <dl className="grid grid-cols-3 gap-3">
                    {d.stats.map((s) => (
                      <div key={s.label} className="rounded-lg border bg-[#0b1220] p-3">
                        <dt className="text-muted-foreground text-[11px]">{s.label}</dt>
                        <dd className="mt-1 font-mono text-sm font-medium">{s.value}</dd>
                      </div>
                    ))}
                  </dl>
                  <p className="text-muted-foreground text-sm leading-relaxed">{d.notes}</p>
                </article>
              ))}
            </div>

            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full min-w-[560px] text-left text-sm">
                <caption className="text-muted-foreground border-b px-4 py-3 text-left text-xs">
                  Planned data partitioning (80 / 10 / 10), from the research proposal
                </caption>
                <thead className="bg-white/[0.02]">
                  <tr>
                    {splitTable.headers.map((h) => (
                      <th key={h} scope="col" className="px-4 py-3 font-medium">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {splitTable.rows.map((row) => (
                    <tr key={row[0]}>
                      {row.map((cell, i) =>
                        i === 0 ? (
                          <th key={i} scope="row" className="px-4 py-3 font-medium">
                            {cell}
                          </th>
                        ) : (
                          <td key={i} className="text-muted-foreground px-4 py-3 font-mono">
                            {cell}
                          </td>
                        ),
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Notice tone="info" title="Repair-cost dataset">
              Each record is designed to contain the affected part, damage type, estimated severity,
              expected repair action and estimated repair cost. Its size and composition will be
              documented once collection is complete.
            </Notice>
          </Section>

          <Section id="evaluation" title="Evaluation plan">
            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full min-w-[480px] text-left text-sm">
                <thead className="bg-white/[0.02]">
                  <tr>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Stage
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Planned measures
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Results
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {evaluationPlan.map((e) => (
                    <tr key={e.stage}>
                      <th scope="row" className="px-4 py-3 font-medium">
                        {e.stage}
                      </th>
                      <td className="text-muted-foreground px-4 py-3">{e.metrics}</td>
                      <td className="px-4 py-3">
                        <Badge variant="neutral">Not yet evaluated</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>

          <Section id="contributions" title="Expected contributions">
            <div className="grid gap-4 sm:grid-cols-2">
              {contributions.map((c) => (
                <div key={c.title} className="bg-card rounded-xl border p-5">
                  <h3 className="text-sm font-semibold">{c.title}</h3>
                  <p className="text-muted-foreground mt-2 text-sm leading-relaxed">{c.body}</p>
                </div>
              ))}
            </div>
          </Section>

          <Section id="limitations" title="Scope & limitations">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="bg-card rounded-xl border p-5">
                <h3 className="text-sm font-semibold">In scope</h3>
                <ul className="text-muted-foreground marker:text-success mt-3 list-disc space-y-2 pl-5 text-sm">
                  {inScope.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
              <div className="bg-card rounded-xl border p-5">
                <h3 className="text-sm font-semibold">Out of scope</h3>
                <ul className="text-muted-foreground marker:text-destructive mt-3 list-disc space-y-2 pl-5 text-sm">
                  {outOfScope.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="rounded-xl border p-5">
              <h3 className="text-sm font-semibold">Known limitations</h3>
              <ul className="text-muted-foreground mt-3 list-disc space-y-2 pl-5 text-sm">
                {limitations.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </div>
          </Section>
        </div>
      </Container>
    </>
  );
}
