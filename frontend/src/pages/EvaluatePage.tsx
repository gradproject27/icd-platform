import { useState } from "react";
import type { DatasetSource, TrialResult } from "../api/c1";
import { tryRule } from "../api/console";
import { counted } from "../components/count";
import { DataTable } from "../components/DataTable";
import { Badge, Card, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { DATASET_LABELS, ENTITY_LABELS, PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";
import { useRules } from "../soc/rules";

/** Runs one rule over stored events. It raises no alert and changes neither the rule nor a record. */
export function EvaluatePage() {
  const { load, reload } = useRules();
  const { hours, label } = useTimeWindow();
  const filters = useUrlFilters();
  const { busy, notice, run } = useAction();
  const [result, setResult] = useState<TrialResult | null>(null);
  return (
    <section>
      <PageHeader title={PAGE_LABELS.evaluate}>
        See what a rule would have found in events that are already stored, with its own limits or with others. Nothing is saved.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the rules">
        {({ items }) => {
          const rule = items.find((item) => item.rule_id === filters.get("rule")) ?? items[0];
          if (!rule) return <Empty title="There are no rules" />;
          return (
            <Card title="Rule and limits" note={`Events of: ${label.toLowerCase()}`}>
              <form
                key={rule.rule_id}
                className="toolbar toolbar--fields"
                onSubmit={(event) => {
                  event.preventDefault();
                  const text = formText(event.currentTarget);
                  const number = (name: string) => (text(name) ? Number(text(name)) : null);
                  void run(
                    tryRule({
                      rule_id: rule.rule_id,
                      dataset_id: text("dataset") as DatasetSource,
                      hours,
                      min_events: number("min_events"),
                      window_minutes: number("window_minutes"),
                    }),
                    (answer) => `${counted(answer.events_read, "event")} read.`,
                    setResult,
                  );
                }}
              >
                <label className="field">
                  Rule
                  <select
                    value={rule.rule_id}
                    onChange={(event) => {
                      setResult(null);
                      filters.set("rule", event.target.value);
                    }}
                  >
                    {items.map((item) => (
                      <option key={item.rule_id} value={item.rule_id}>{item.title}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Log source
                  <select name="dataset">
                    {rule.sources.map((source) => (
                      <option key={source} value={source}>{(DATASET_LABELS as Record<string, string>)[source] ?? source}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Events needed
                  <input name="min_events" type="number" min={1} max={10000} defaultValue={rule.min_events} />
                </label>
                <label className="field">
                  Within (minutes)
                  <input name="window_minutes" type="number" min={1} max={1440} defaultValue={rule.window_minutes || ""} />
                </label>
                <button type="submit" className="button--primary" disabled={busy}>{busy ? "Reading the events…" : "Try it"}</button>
              </form>
              <NoticeLine notice={notice} />
            </Card>
          );
        }}
      </Loaded>
      {result && <Result result={result} />}
    </section>
  );
}

function Result({ result }: { result: TrialResult }) {
  const difference = result.as_tried - result.as_shipped;
  return (
    <>
      <StatRow>
        <Stat label="Events read" value={result.events_read} note={result.capped ? "Only the newest ones; there are more" : "All in this range"} />
        <Stat label="Alerts with these limits" value={result.as_tried} tone="accent" />
        <Stat label="Alerts as the rule is now" value={result.as_shipped} />
        <Stat label="Difference" value={difference > 0 ? `+${difference}` : String(difference)} tone={difference === 0 ? undefined : "warn"} />
      </StatRow>
      <Card title="What it would report" action={<Badge>Not saved</Badge>}>
        {result.findings.length === 0 ? (
          <Empty title="It would report nothing in these events" />
        ) : (
          <DataTable
            caption="Findings of the trial"
            rows={result.findings}
            rowKey={(finding) => `${finding.first_event_at}|${Object.values(finding.entities).join("|")}`}
            columns={[
              {
                key: "where",
                header: "Where",
                rowHeader: true,
                renderCell: (finding) => Object.entries(finding.entities).filter(([, value]) => value).map(([key, value]) => (
                  <span key={key} className="cell-note">{ENTITY_LABELS[key] ?? key} <span className="mono">{value}</span></span>
                )),
              },
              { key: "events", header: "Events", renderCell: (finding) => <span className="num">{finding.event_count}</span> },
              { key: "first", header: "First", renderCell: (finding) => formatLocalDateTime(finding.first_event_at) },
              { key: "last", header: "Last", renderCell: (finding) => formatLocalDateTime(finding.last_event_at) },
            ]}
          />
        )}
      </Card>
    </>
  );
}
