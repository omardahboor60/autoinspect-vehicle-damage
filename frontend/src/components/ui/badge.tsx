import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex w-fit shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3",
  {
    variants: {
      variant: {
        default: "border-primary/40 bg-primary/15 text-blue-200",
        cyan: "border-highlight/30 bg-highlight/10 text-cyan-200",
        neutral: "border-border-strong bg-white/[0.03] text-muted-foreground",
        success: "border-success/30 bg-success/10 text-emerald-200",
        warning: "border-warning/30 bg-warning/10 text-amber-200",
        danger: "border-destructive/30 bg-destructive/10 text-red-200",
        fixture:
          "border-fuchsia-400/40 bg-fuchsia-500/15 font-semibold tracking-wide text-fuchsia-200 uppercase",
      },
    },
    defaultVariants: { variant: "neutral" },
  },
);

export interface BadgeProps
  extends React.ComponentProps<"span">, VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
