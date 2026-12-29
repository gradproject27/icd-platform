import { Link } from "react-router";
import type { Digest, Verdict } from "../api/c1";
import type { RiskLevel } from "../api/contracts";
import { getDigest } from "../api/console";
import { durationText } from "../components/duration";
import { Card, Chips, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { INCIDENT_STATUS_LABELS, PAGE_LABELS, RISK_LEVEL_LABELS, VERDICT_LABELS } from "../labels";
import { BarTable } from "../overview/charts";

const PERIODS = [["7", "Week"], ["30", "Month"], ["90", "Quarter"]] as const;

/** One page for people who do not use ICD. It only repeats counted figures; no model writes here. */
export function DigestPage() {
  const filters = useUrlFilters();
  const days = oneOf(filters.get("days"), PERIODS.map(([key]) => key)) ?? "7";
  const { load, reload } = useLoad((signal) => getDigest(Number(days), signal), "the digest", days);
  return (
    <section className="digest">
      <PageHeader
        title={PAGE_LABELS.digest}
        actions={
          <>
            <Chips label="Period" value={days} options={PERIODS} onChange={(value) => filters.set("days", value)} />
            <button type="button" className="button--primary" onClick={() => window.print()}>
              Print or save as PDF
            </button>
          </>
        }
      >
        The security work of one period, in figures that ICD counted.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the digest">
        {(digest) => <Report digest={digest} />}
      </Loaded>
    </section>
  );
}

function change(now: number, before: number): string {
  if (before === 0) return "Nothing in the period before to compare with";
  const share = Math.round(((now - before) / before) * 100);
  return share === 0 ? "The same as in the period before" : `${Math.abs(share)}% ${share > 0 ? "more" : "fewer"} than in the period before (${before})`;
}

function Report({ digest }: { digest: Digest }) {
  const verdicts = (Object.keys(VERDICT_LABELS) as Verdict[]).filter((key) => digest.verdicts[key]);
  return (
    <>
      <p>
        <strong>{formatLocalDateTime(digest.start).slice(0, 10)}</strong> to <strong>{formatLocalDateTime(digest.end).slice(0, 10)}</strong>
      </p>
      <StatRow>
        <Stat label="Events checked" value={digest.events} />
        <Stat label="Alerts" value={digest.alerts} />
        <Stat label="Incidents" value={digest.incidents} note={change(digest.incidents, digest.incidents_before)} tone="accent" />
        <Stat label="Still open" value={digest.open} note={digest.overdue ? `${digest.overdue} past their target` : "None past its target"} tone={digest.overdue ? "warn" : undefined} />
        <Stat label="Median time to a decision" value={durationText(digest.median_decide_seconds)} />
      </StatRow>
      <div className="card-grid">
        <Card title="Incidents by risk level">
          <BarTable
            caption="Incidents by risk level"
            rows={(["high", "medium", "low"] as RiskLevel[]).map((level) => ({ key: level, label: RISK_LEVEL_LABELS[level], count: digest.by_level[level] ?? 0, tone: `risk-${level}` }))}
          />
        </Card>
        <Card title="Most frequent types">
          {digest.top_types.length === 0 ? <p className="muted">None.</p> : <BarTable caption="Incident types" rows={digest.top_types.map(({ name, count }) => ({ key: name, label: name, count, tone: "accent" }))} />}
        </Card>
        <Card title="Highest risk in this period" className="card--wide">
          {digest.notable.length === 0 ? (
            <p className="muted">No scored incident in this period.</p>
          ) : (
            <ul className="pairs">
              {digest.notable.map((item) => (
                <li key={item.incident_id}>
                  <span>
                    <Link to={`/incidents/${encodeURIComponent(item.incident_id)}`}>{item.incident_type ?? "Not classified"}</Link>{" "}
                    <span className="muted">{item.incident_id}, {INCIDENT_STATUS_LABELS[item.status]}</span>
                  </span>
                  <strong>
                    {item.score ?? "—"} {item.level && RISK_LEVEL_LABELS[item.level]}
                  </strong>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
      <Card title="What to know when you read this">
        <ul className="plain-list">
          <li>
            {verdicts.length === 0
              ? "Nobody recorded a verdict in this period, so it is not known how many incidents were real attacks."
              : `Verdicts recorded by people: ${verdicts.map((key) => `${VERDICT_LABELS[key]} ${digest.verdicts[key]}`).join(", ")}.`}
          </li>
          <li>Response actions recorded: {digest.simulated_actions}. ICD simulates them and changed no real system.</li>
          <li>The figures cover only the logs that reached ICD. The <Link to="/advisor">Coverage Advisor</Link> shows what is missing.</li>
        </ul>
      </Card>
    </>
  );
}
