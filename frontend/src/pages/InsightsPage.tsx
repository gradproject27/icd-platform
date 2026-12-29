import type { InsightFigures, Verdict } from "../api/c1";
import { getInsights } from "../api/console";
import { counted } from "../components/count";
import { durationText } from "../components/duration";
import { Card, Empty, Loaded, Meter, PageHeader, Stat, StatRow } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { DECISION_LABELS, PAGE_LABELS, VERDICT_LABELS } from "../labels";
import { BarTable, StackedBar, TimeColumns } from "../overview/charts";
import { perDay } from "../overview/metrics";
import { useTimeWindow } from "../shell/timeWindow";

const VERDICT_TONE: Record<Verdict, string> = { true_positive: "bad", benign_true_positive: "warn", false_positive: "quiet" };

export function InsightsPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getInsights({ hours }, signal), "the insights", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.insights}>How well detection and decisions work. {label}, by the time ICD received the data.</PageHeader>
      <Loaded load={load} reload={reload} what="the insights">
        {(figures) => (figures.incidents + figures.alerts === 0 ? <Empty title="Nothing to measure in this time range">Choose a longer range in the top bar, or send logs to ICD.</Empty> : <Figures figures={figures} />)}
      </Loaded>
    </section>
  );
}

function Figures({ figures }: { figures: InsightFigures }) {
  const verdicts = Object.keys(VERDICT_LABELS) as Verdict[];
  const judged = verdicts.reduce((sum, verdict) => sum + (figures.verdicts[verdict] ?? 0), 0);
  return (
    <>
      <StatRow>
        <Stat label="Alerts" value={figures.alerts} note="From rules and source tools" to="/alerts" tone="accent" />
        <Stat label="Incidents" value={figures.incidents} note="Correlated activity" to="/incidents" />
        <Stat label="Decided" value={figures.decided} note={`of ${counted(figures.incidents, "incident")}`} tone="ok" />
        <Stat label="Time to take" value={durationText(figures.median_take_seconds)} note="Median until somebody owns it" />
        <Stat label="Time to decide" value={durationText(figures.median_decide_seconds)} note="Median until a person decides" />
      </StatRow>
      <div className="card-grid">
        <Card title="Alerts per day" note="Days in UTC">
          <TimeColumns series={perDay(figures.days.map((day) => ({ day: day.day, count: day.alerts })))} what="Alerts" counted="Alerts" />
        </Card>
        <Card title="Incidents per day" note="Days in UTC">
          <TimeColumns series={perDay(figures.days.map((day) => ({ day: day.day, count: day.incidents })))} what="Incidents" />
        </Card>
        <Card title="What incidents turned out to be" note="Verdicts that people recorded">
          {judged === 0 ? (
            <p className="muted">No incident has a verdict yet, so the quality of detection cannot be stated.</p>
          ) : (
            <>
              <StackedBar label="Verdicts" rows={verdicts.map((key) => ({ key, label: VERDICT_LABELS[key], count: figures.verdicts[key] ?? 0, tone: VERDICT_TONE[key] }))} />
              <Meter label="Incidents with a verdict" part={judged} whole={figures.incidents} />
            </>
          )}
        </Card>
        <Card title="What people decided" note="Responses in ICD are simulated">
          {figures.decisions.length === 0 ? (
            <p className="muted">Nobody has decided on a proposal in this time range.</p>
          ) : (
            <BarTable caption="Decisions" rows={figures.decisions.map(({ name, count }) => ({ key: name, label: DECISION_LABELS[name] ?? name, count, tone: "accent" }))} />
          )}
        </Card>
        <Card title="Most frequent incident types" className="card--wide">
          {figures.incident_types.length === 0 ? (
            <p className="muted">No incident has a type yet.</p>
          ) : (
            <BarTable caption="Incident types" rows={figures.incident_types.map(({ name, count }) => ({ key: name, label: name, count, to: `/incidents?q=${encodeURIComponent(name)}`, tone: "accent" }))} />
          )}
        </Card>
      </div>
    </>
  );
}
