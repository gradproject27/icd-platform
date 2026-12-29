import type { IncidentSummary, Severity, Verdict } from "../api/c1";
import { DETECTED_BY_LABELS, SEVERITY_LABELS, VERDICT_LABELS } from "../labels";

const BARS: Record<Severity, number> = { critical: 4, high: 3, medium: 2, low: 1, info: 0 };

/** How serious an alert is by itself. Bars and text carry it; the colour is extra. */
export function AlertSeverity({ severity }: { severity: Severity }) {
  return (
    <span className={`chip chip--alert-${severity}`}>
      <SeverityBars severity={severity} />
      {SEVERITY_LABELS[severity]}
    </span>
  );
}

export function SeverityBars({ severity }: { severity: Severity }) {
  return (
    <svg className="chip__shape" viewBox="0 0 10 10" aria-hidden="true" focusable="false">
      {[0, 1, 2, 3].map((bar) => (
        <rect
          key={bar}
          x={bar * 2.6}
          y={7 - bar * 2}
          width="1.8"
          height={3 + bar * 2}
          fill="currentColor"
          opacity={bar < BARS[severity] ? 1 : 0.25}
        />
      ))}
    </svg>
  );
}

export function VerdictText({ verdict }: { verdict: Verdict | null }) {
  return verdict ? <span className={`verdict verdict--${verdict}`}>{VERDICT_LABELS[verdict]}</span> : <span className="muted">None yet</span>;
}

/** What made an incident's events suspicious. A dataset label is an answer key, not a detection. */
export function DetectedBy({ by }: { by: IncidentSummary["detected_by"] }) {
  return <>{by.length > 0 ? by.map((source) => DETECTED_BY_LABELS[source]).join(", ") : "-"}</>;
}
