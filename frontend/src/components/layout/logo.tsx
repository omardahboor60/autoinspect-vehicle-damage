import Link from "next/link";

import { cn } from "@/lib/utils";

/** Inspection-frame mark: corner brackets around a vehicle roofline and a focus point. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-8", className)}>
      <rect width="32" height="32" rx="8" fill="#111827" />
      <rect
        x="0.5"
        y="0.5"
        width="31"
        height="31"
        rx="7.5"
        fill="none"
        stroke="rgb(148 163 184 / 0.25)"
      />
      <g fill="none" stroke="#22D3EE" strokeWidth="1.8" strokeLinecap="round">
        <path d="M7 11V8.5A1.5 1.5 0 0 1 8.5 7H11" />
        <path d="M21 7h2.5A1.5 1.5 0 0 1 25 8.5V11" />
        <path d="M25 21v2.5a1.5 1.5 0 0 1-1.5 1.5H21" />
        <path d="M11 25H8.5A1.5 1.5 0 0 1 7 23.5V21" />
      </g>
      <path
        d="M9.5 19.5h13l-1.6-3.6a2 2 0 0 0-1.8-1.2h-6.2a2 2 0 0 0-1.8 1.2z"
        fill="none"
        stroke="#2563EB"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <circle cx="16" cy="19.5" r="1.6" fill="#22D3EE" />
    </svg>
  );
}

export function Logo({ className, href = "/" }: { className?: string; href?: string }) {
  return (
    <Link
      href={href}
      className={cn(
        "group focus-visible:ring-ring inline-flex items-center gap-2.5 rounded-lg outline-none focus-visible:ring-2",
        className,
      )}
      aria-label="AutoInspect AI, home"
    >
      <LogoMark />
      <span className="font-display text-foreground text-[15px] font-semibold tracking-tight">
        AutoInspect<span className="text-highlight"> AI</span>
      </span>
    </Link>
  );
}
