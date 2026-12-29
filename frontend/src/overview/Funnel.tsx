import type { InsightFigures, OperationsFigures } from "../api/c1";
import { getCoverage, getInsights, getOperations } from "../api/console";
import { counted } from "../components/count";
import { durationText } from "../components/duration";
import { Card, Loaded, Meter, Stat, StatRow } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { PipelineStages } from "../soc/PipelineStages";
import { useTimeWindow } from "../shell/timeWindow";

/** From raw events to decisions, for the chosen time range. The database counts; nothing is estimated. */
export function Funnel() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad(
    async (signal) => {
      const [operations, insights, coverage] = await Promise.all([getOperations({ hours }, signal), getInsights({ hours }, signal), getCoverage({ hours }, signal)]);
      return { operations, insights, coverage };
    },
    "the pipeline figures",
    String(hours),
  );
  return (
    <section aria-labelledby="funnel-heading">
      <header className="section-head">
        <div>
          <h2 id="funnel-heading">Operations funnel</h2>
          <p>From events to decisions</p>
        </div>
        <span>{label}</span>
      </header>
      <Loaded load={load} reload={reload} what="the pipeline figures">
        {({ operations, insights, coverage }) => (
          <>
            <Figures operations={operations} insights={insights} />
            <div className="overview-grid overview-grid--pairs">
              <Card title="Efficiency report" note="How much of the raw signal needs a person">
                <Meter label="Events that are suspicious" note="Reported by a rule, a source tool or a dataset label" part={operations.suspicious_events} whole={operations.events} />
                <Meter label="Incidents with a decision" note="Decided by a person" part={operations.decided} whole={operations.incidents} tone="ok" />
                <Meter label="ATT&CK techniques seen" note="In alerts, of the techniques that a rule covers" part={coverage.techniques_with_alert} whole={Math.max(coverage.techniques_with_rule, coverage.techniques_with_alert)} tone="violet" />
              </Card>
              <Card title="Pipeline health" note="Read, check, explain">
                <PipelineStages jobs={operations.jobs} />
              </Card>
            </div>
          </>
        )}
      </Loaded>
    </section>
  );
}

function Figures({ operations, insights }: { operations: OperationsFigures; insights: InsightFigures }) {
  const perIncident = operations.incidents > 0 ? (operations.suspicious_events / operations.incidents).toFixed(1) : null;
  return (
    <StatRow>
      <Stat label="Events checked" value={operations.events} note={counted(operations.uploads, "file")} to="/operations" />
      <Stat label="Suspicious events" value={operations.suspicious_events} note="Need an explanation" />
      <Stat label="Alerts generated" value={operations.alerts} note="From rules and tools" to="/alerts" />
      <Stat label="Events per incident" value={perIncident} note="Suspicious events grouped into one" />
      <Stat label="Time to take" value={insights.median_take_seconds === null ? null : durationText(insights.median_take_seconds)} note={insights.median_take_seconds === null ? "Not measured: nobody took one" : "Median"} />
      <Stat label="Time to decide" value={insights.median_decide_seconds === null ? null : durationText(insights.median_decide_seconds)} note={insights.median_decide_seconds === null ? "Not measured: no decision" : "Median"} />
    </StatRow>
  );
}
