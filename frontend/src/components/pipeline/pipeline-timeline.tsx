import { Reveal } from "@/components/motion/reveal";
import { Badge } from "@/components/ui/badge";
import { pipelineStages, stageKindLabel, type StageKind } from "@/lib/pipeline";
import { cn } from "@/lib/utils";

const kindStyles: Record<StageKind, string> = {
  input: "border-border-strong text-muted-foreground",
  model: "border-primary/50 text-blue-300",
  rule: "border-highlight/40 text-highlight",
  output: "border-border-strong text-foreground",
};

/** Vertical, numbered visualization of the seven research pipeline stages. */
export function PipelineTimeline() {
  return (
    <ol className="relative flex flex-col gap-3" aria-label="AutoInspect AI pipeline stages">
      {pipelineStages.map((stage, index) => {
        const Icon = stage.icon;
        const last = index === pipelineStages.length - 1;
        return (
          <Reveal
            as="li"
            key={stage.id}
            delay={index * 0.04}
            className="relative flex gap-4 sm:gap-5"
          >
            {/* Connector rail */}
            <div className="relative flex flex-col items-center">
              <div
                className={cn(
                  "z-10 flex size-11 shrink-0 items-center justify-center rounded-xl border bg-[#0b1322]",
                  kindStyles[stage.kind],
                )}
              >
                <Icon aria-hidden="true" className="size-5" />
              </div>
              {!last ? (
                <div
                  aria-hidden="true"
                  className="from-primary/50 via-border-strong to-border w-px flex-1 bg-gradient-to-b"
                />
              ) : null}
            </div>

            <div className={cn("bg-card/70 flex-1 rounded-xl border p-4 sm:p-5", !last && "mb-1")}>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <span className="text-muted-foreground font-mono text-xs">
                  {String(stage.step).padStart(2, "0")}
                </span>
                <h3 className="text-base font-semibold">{stage.title}</h3>
                <Badge
                  variant={
                    stage.kind === "model" ? "default" : stage.kind === "rule" ? "cyan" : "neutral"
                  }
                >
                  {stageKindLabel[stage.kind]}
                </Badge>
              </div>
              <p className="text-muted-foreground mt-2 text-sm leading-relaxed">
                {stage.description}
              </p>
              <p className="text-muted-foreground/80 mt-3 font-mono text-xs">{stage.method}</p>
            </div>
          </Reveal>
        );
      })}
    </ol>
  );
}
