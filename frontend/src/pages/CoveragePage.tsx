import { useState } from "react";
import { Link } from "react-router";
import type { Coverage, TechniqueCoverage } from "../api/c1";
import { getCoverage } from "../api/console";
import { counted } from "../components/count";
import { Chips, Loaded, Meter, PageHeader, Stat, StatRow } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

const stateOf = (technique: TechniqueCoverage) =>
  technique.alerts > 0 ? "seen" : technique.rules_enabled > 0 ? "ready" : technique.rules.length > 0 ? "off" : "none";
const STATE_TEXT = { seen: "Alerts raised", ready: "Rule active, nothing seen", off: "Rule switched off", none: "No rule" } as const;
type State = keyof typeof STATE_TEXT;

/** ATT&CK techniques by tactic. A cell says what ICD has a rule for; it never claims protection. */
export function CoveragePage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getCoverage({ hours }, signal), "the coverage", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.coverage} actions={<Link className="button" to="/advisor">What is missing</Link>}>
        ATT&CK techniques that a rule or a source tool can report. {label}. A technique with a rule can still be missed.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the coverage">
        {(coverage) => <Matrix coverage={coverage} />}
      </Loaded>
    </section>
  );
}

function Matrix({ coverage }: { coverage: Coverage }) {
  const [state, setState] = useState<State | "">("");
  const [open, setOpen] = useState<TechniqueCoverage | null>(null);
  const all = coverage.tactics.flatMap((tactic) => tactic.techniques);
  const unique = new Set(all.map((technique) => technique.technique_id)).size;
  return (
    <>
      <StatRow>
        <Stat label="Detection rules" value={coverage.rules} to="/rules" />
        <Stat label="Techniques with a rule" value={coverage.techniques_with_rule} tone="accent" />
        <Stat label="Techniques seen" value={coverage.techniques_with_alert} note="In an alert of this time range" tone="ok" />
        <Stat label="Alerts without a technique" value={coverage.unmapped_alerts} note="The source tool did not name one" tone="warn" />
      </StatRow>
      <Meter label="Of the techniques on this page, seen in alerts" part={coverage.techniques_with_alert} whole={unique} tone="ok" />
      <Chips label="State" value={state} options={[["", "All"], ...(Object.keys(STATE_TEXT) as State[]).filter((key) => key !== "none").map((key) => [key, STATE_TEXT[key]] as const)]} onChange={setState} />
      <div className="matrix-layout">
        <div className="matrix" role="group" aria-label="ATT&CK matrix">
          {coverage.tactics.map((tactic) => (
            <section key={tactic.tactic_id} className="matrix__tactic" aria-label={tactic.name}>
              <h2>
                {tactic.name} <small>{tactic.techniques.length}</small>
              </h2>
              <ul>
                {tactic.techniques
                  .filter((technique) => !state || stateOf(technique) === state)
                  .map((technique) => (
                    <li key={technique.technique_id}>
                      <button
                        type="button"
                        className={`matrix__cell matrix__cell--${stateOf(technique)}`}
                        aria-pressed={open?.technique_id === technique.technique_id}
                        onClick={() => setOpen(technique)}
                      >
                        <span className="mono">{technique.technique_id}</span>
                        <span>{technique.name}</span>
                        <small>{technique.alerts > 0 ? counted(technique.alerts, "alert") : STATE_TEXT[stateOf(technique)]}</small>
                      </button>
                    </li>
                  ))}
                {tactic.techniques.length === 0 && <li className="matrix__none">Nothing reports this tactic</li>}
              </ul>
            </section>
          ))}
        </div>
        {open && (
          <aside className="side-panel" aria-label={`Technique ${open.technique_id}`}>
            <header className="side-panel__head">
              <h2>{open.name}</h2>
              <button type="button" className="button--quiet" onClick={() => setOpen(null)}>Close</button>
            </header>
            <p className="mono">{open.technique_id}</p>
            <p>{STATE_TEXT[stateOf(open)]}.</p>
            <h3>Rules</h3>
            {open.rules.length === 0 ? (
              <p className="muted">None. A source tool reported it.</p>
            ) : (
              <ul className="plain-list">
                {open.rules.map((rule) => (
                  <li key={rule}>
                    <Link to={`/rules/${encodeURIComponent(rule)}`}>{rule}</Link>
                  </li>
                ))}
              </ul>
            )}
            <h3>Alerts</h3>
            {open.alerts === 0 ? <p className="muted">None in this time range.</p> : <p><Link to={`/alerts?technique=${encodeURIComponent(open.technique_id)}`}>{counted(open.alerts, "alert")}</Link>{open.last_alert_at && <>, last <RelativeAbsoluteTime iso={open.last_alert_at} /></>}</p>}
          </aside>
        )}
      </div>
    </>
  );
}
