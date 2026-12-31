import { cn } from "@/lib/utils";

interface VehicleWireframeProps {
  className?: string;
  /** Draw illustrative concept regions (never model output). */
  showConceptRegions?: boolean;
  title?: string;
  /** Unique prefix for SVG defs when the wireframe appears more than once on a page. */
  idPrefix?: string;
}

/**
 * Line-art side profile of a generic sedan, used for illustrative interface concepts.
 * Deliberately schematic: it must never be mistaken for an analysed photograph.
 */
export function VehicleWireframe({
  className,
  showConceptRegions = true,
  title = "Schematic vehicle side profile (illustration)",
  idPrefix = "vw",
}: VehicleWireframeProps) {
  const bodyId = `${idPrefix}-body`;
  const hatchId = `${idPrefix}-hatch`;
  return (
    <svg
      viewBox="0 0 600 230"
      role="img"
      aria-label={title}
      className={cn("h-auto w-full", className)}
    >
      <defs>
        <linearGradient id={bodyId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#1e293b" stopOpacity="0.9" />
          <stop offset="100%" stopColor="#0f172a" stopOpacity="0.9" />
        </linearGradient>
        <pattern
          id={hatchId}
          width="6"
          height="6"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <line x1="0" y1="0" x2="0" y2="6" stroke="#f97316" strokeWidth="2" strokeOpacity="0.55" />
        </pattern>
      </defs>

      {/* Ground shadow */}
      <ellipse cx="300" cy="206" rx="250" ry="8" fill="#000" opacity="0.45" />

      {/* Body */}
      <path
        d="M38 168 L38 138 Q40 124 62 118 L150 108 Q175 76 205 68 L330 62 Q360 64 395 100 L405 108 L515 118 Q552 124 560 140 L562 166 Q562 172 556 172 L505 172 A42 42 0 0 0 421 172 L185 172 A42 42 0 0 0 101 172 L44 172 Q38 172 38 168 Z"
        fill={`url(#${bodyId})`}
        stroke="#64748b"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />

      {/* Glasshouse */}
      <path
        d="M166 108 Q186 82 210 76 L298 72 L298 108 Z"
        fill="#0b1322"
        stroke="#475569"
        strokeWidth="1.2"
      />
      <path
        d="M308 72 L328 71 Q352 74 382 106 L308 108 Z"
        fill="#0b1322"
        stroke="#475569"
        strokeWidth="1.2"
      />

      {/* Panel lines */}
      <g stroke="#475569" strokeWidth="1" fill="none">
        <path d="M303 70 L303 168" />
        <path d="M160 112 L162 168" />
        <path d="M405 110 L410 166" />
        <path d="M44 146 L100 146" />
        <path d="M520 132 L556 140" />
        <path d="M250 128 L272 128" />
        <path d="M350 128 L372 128" />
      </g>
      {/* Lamps */}
      <path
        d="M540 126 L556 134 L556 142 L536 136 Z"
        fill="#1e3a5f"
        stroke="#64748b"
        strokeWidth="1"
      />
      <path d="M40 128 L58 124 L58 134 L40 136 Z" fill="#3f1d24" stroke="#64748b" strokeWidth="1" />

      {/* Wheels */}
      {[143, 463].map((cx) => (
        <g key={cx}>
          <circle cx={cx} cy="172" r="33" fill="#05080f" stroke="#475569" strokeWidth="1.5" />
          <circle cx={cx} cy="172" r="19" fill="none" stroke="#334155" strokeWidth="1.5" />
          <circle cx={cx} cy="172" r="4" fill="#475569" />
        </g>
      ))}

      {showConceptRegions ? (
        <g>
          {/* Concept part region: front door */}
          <path
            d="M306 110 L404 112 L408 166 L306 166 Z"
            fill="#22d3ee"
            fillOpacity="0.1"
            stroke="#22d3ee"
            strokeWidth="1.5"
            strokeDasharray="5 4"
          />
          {/* Concept damage region: rear door */}
          <path
            d="M214 132 Q226 120 246 126 Q262 131 258 146 Q252 160 232 156 Q212 152 214 132 Z"
            fill={`url(#${hatchId})`}
            stroke="#f97316"
            strokeWidth="1.5"
          />
          {/* Leader-line labels */}
          <g fontFamily="var(--font-jetbrains-mono), monospace" fontSize="11">
            <path d="M236 128 L196 36" stroke="#f97316" strokeOpacity="0.6" fill="none" />
            <rect
              x="140"
              y="16"
              width="112"
              height="22"
              rx="5"
              fill="#1a0f08"
              stroke="#f97316"
              strokeOpacity="0.5"
            />
            <text x="196" y="31" fill="#fed7aa" textAnchor="middle">
              damage region
            </text>
            <path d="M356 112 L420 36" stroke="#22d3ee" strokeOpacity="0.6" fill="none" />
            <rect
              x="370"
              y="16"
              width="100"
              height="22"
              rx="5"
              fill="#06161c"
              stroke="#22d3ee"
              strokeOpacity="0.5"
            />
            <text x="420" y="31" fill="#a5f3fc" textAnchor="middle">
              part region
            </text>
          </g>
        </g>
      ) : null}
    </svg>
  );
}
