import type { LucideIcon } from "lucide-react";
import { Calculator, Crosshair, Gauge, Link2 } from "lucide-react";
import type * as React from "react";

import { Badge } from "@/components/ui/badge";
import type {
  Association,
  CostResult,
  DamageFinding,
  PartInstance,
  SeverityResult,
} from "@/features/results/types";
import { cn } from "@/lib/utils";

function humanize(label: string) {
  return label.replace(/[_-]+/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function Row({
  icon: Icon,
  label,
  children,
}: {
  icon: LucideIcon;
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3 py-2.5">
      <Icon aria-hidden="true" className="text-muted-foreground mt-0.5 size-4 shrink-0" />
      <dt className="text-muted-foreground w-24 shrink-0 text-sm">{label}</dt>
      <dd className="min-w-0 flex-1 text-sm">{children}</dd>
    </div>
  );
}

function Reason({ text }: { text: string | null }) {
  if (!text) return null;
  return <span className="text-muted-foreground mt-0.5 block text-xs">{humanize(text)}</span>;
}

export function AssociationValue({
  association,
  parts,
}: {
  association: Association;
  parts: PartInstance[];
}) {
  if (association.status === "assigned" && association.partRef !== null) {
    const part = parts[association.partRef];
    return <span>{part ? humanize(part.classLabel) : "Unknown part reference"}</span>;
  }
  return (
    <span>
      <Badge variant="warning">
        {association.status === "ambiguous" ? "Ambiguous" : "Not linked to a part"}
      </Badge>
      <Reason text={association.reason} />
    </span>
  );
}

export function SeverityValue({ severity }: { severity: SeverityResult }) {
  const ratio =
    severity.damageRatio !== null ? (
      <span className="text-muted-foreground font-mono text-xs">
        damage ratio {(severity.damageRatio * 100).toFixed(1)}%
      </span>
    ) : null;

  if (severity.status === "assessed" && severity.severity) {
    return (
      <span className="flex flex-col gap-1">
        <Badge
          variant={
            severity.severity === "severe"
              ? "danger"
              : severity.severity === "moderate"
                ? "warning"
                : "success"
          }
        >
          {humanize(severity.severity)}
        </Badge>
        {ratio}
        <span className="text-muted-foreground text-xs">
          Estimated from the damage type, not by a repair professional
        </span>
      </span>
    );
  }
  if (severity.status === "uncalibrated") {
    return (
      <span className="flex flex-col gap-1">
        <Badge variant="neutral">Not assessed</Badge>
        {ratio}
        <span className="text-muted-foreground text-xs">
          No severity rule was active for this analysis.
        </span>
      </span>
    );
  }
  return (
    <span>
      <Badge variant="neutral">Not assessable</Badge>
      <Reason text={severity.reason} />
    </span>
  );
}

export function CostValue({ cost }: { cost: CostResult }) {
  if (cost.status === "estimated" && cost.pointEstimate !== null && cost.currency) {
    const fmt = new Intl.NumberFormat(undefined, { style: "currency", currency: cost.currency });
    return (
      <span className="flex flex-col gap-0.5">
        <span className="font-medium">{fmt.format(cost.pointEstimate)}</span>
        {cost.interval ? (
          <span className="text-muted-foreground text-xs">
            Range {fmt.format(cost.interval[0])} to {fmt.format(cost.interval[1])}
          </span>
        ) : null}
        <span className="text-muted-foreground text-xs">Preliminary estimate, not a quotation</span>
      </span>
    );
  }
  return (
    <span>
      <Badge variant="neutral">
        {cost.status === "model_unavailable" ? "Cost model unavailable" : "Not estimable"}
      </Badge>
      <Reason text={cost.reason} />
    </span>
  );
}

interface FindingCardProps {
  index: number;
  finding: DamageFinding;
  parts: PartInstance[];
  active?: boolean;
  onSelect?: () => void;
}

export function FindingCard({ index, finding, parts, active, onSelect }: FindingCardProps) {
  const { damage } = finding;
  return (
    <article
      className={cn(
        "bg-card rounded-xl border transition-colors",
        active ? "border-mask-damage/60 ring-mask-damage/30 ring-1" : "hover:border-border-strong",
      )}
      aria-label={`Damage finding ${index + 1}`}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={active}
        className="focus-visible:ring-ring flex w-full items-center justify-between gap-3 rounded-t-xl border-b px-4 py-3 text-left outline-none focus-visible:ring-2"
      >
        <span className="flex items-center gap-2 text-sm font-semibold">
          <span className="text-muted-foreground font-mono text-xs">#{index + 1}</span>
          {humanize(damage.classLabel)}
        </span>
        <span className="text-muted-foreground font-mono text-xs">
          {damage.confidence !== null
            ? `model confidence ${damage.confidence.toFixed(2)}`
            : "no model score"}
        </span>
      </button>
      <dl className="divide-y px-4">
        <Row icon={Crosshair} label="Damage type">
          {humanize(damage.classLabel)}
        </Row>
        <Row icon={Link2} label="Affected part">
          <AssociationValue association={finding.association} parts={parts} />
        </Row>
        <Row icon={Gauge} label="Severity">
          <SeverityValue severity={finding.severity} />
        </Row>
        <Row icon={Calculator} label="Repair cost">
          <CostValue cost={finding.cost} />
        </Row>
      </dl>
    </article>
  );
}
