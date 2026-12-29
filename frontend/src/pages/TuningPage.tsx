import { Link } from "react-router";
import type { RuleQuality } from "../api/c1";
import { getQuality } from "../api/console";
import { DataTable } from "../components/DataTable";
import { Badge, Empty, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { DETECTED_BY_LABELS, PAGE_LABELS, VERDICT_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

const judged = (rule: RuleQuality) => rule.true_positive + rule.benign_true_positive + rule.false_positive;
/** Fewer verdicts than this say too little about a rule to put a share on it. */
const ENOUGH_VERDICTS = 5;

export function TuningPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getQuality({ hours }, signal), "the quality of the rules", String(hours));
  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.tuning}
        actions={
          <>
            <Link className="button" to="/expected-activity">Expected activity</Link>
            <Link className="button" to="/evaluate">Try a rule on history</Link>
          </>
        }
      >
        Which rules cost the most time, judged by the verdicts that people gave the incidents. {label}.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the quality of the rules">
        {({ items }) => {
          const sum = (key: "alerts" | "false_positive" | "undecided" | "explained") => items.reduce((total, rule) => total + rule[key], 0);
          if (items.length === 0) return <Empty title="No rule raised an alert in this time range" />;
          return (
            <>
              <StatRow>
                <Stat label="Alerts" value={sum("alerts")} to="/alerts" tone="accent" />
                <Stat label="Explained as expected" value={sum("explained")} note="Marked, never hidden from the count" />
                <Stat label="In false positives" value={sum("false_positive")} note="Incidents judged a false positive" tone="bad" />
                <Stat label="Without a verdict" value={sum("undecided")} note="Say nothing about quality yet" tone="warn" />
              </StatRow>
              <DataTable
                caption="Rules by the work they cause"
                rows={items}
                rowKey={(rule) => `${rule.source}|${rule.rule_id}`}
                columns={[
                  {
                    key: "rule",
                    header: "Rule",
                    rowHeader: true,
                    renderCell: (rule) => (
                      <>
                        {rule.source === "icd_rule" ? <Link to={`/rules/${encodeURIComponent(rule.rule_id)}`}>{rule.title}</Link> : rule.title}
                        <span className="cell-note">
                          {DETECTED_BY_LABELS[rule.source]} {!rule.enabled && <Badge tone="warn">Switched off</Badge>}
                        </span>
                      </>
                    ),
                  },
                  { key: "alerts", header: "Alerts", renderCell: (rule) => <Link className="num" to={`/alerts?rule=${encodeURIComponent(rule.rule_id)}`}>{rule.alerts}</Link> },
                  { key: "explained", header: "Expected", renderCell: (rule) => <span className="num">{rule.explained}</span> },
                  { key: "incidents", header: "Incidents", renderCell: (rule) => <span className="num">{rule.incidents}</span> },
                  ...(["true_positive", "benign_true_positive", "false_positive"] as const).map((key) => ({
                    key,
                    header: VERDICT_LABELS[key],
                    renderCell: (rule: RuleQuality) => <span className="num">{rule[key]}</span>,
                  })),
                  { key: "undecided", header: "No verdict", renderCell: (rule) => <span className="num">{rule.undecided}</span> },
                  {
                    key: "share",
                    header: "False positives",
                    renderCell: (rule) =>
                      judged(rule) < ENOUGH_VERDICTS ? (
                        <span className="muted">Too few verdicts</span>
                      ) : (
                        `${Math.round((rule.false_positive / judged(rule)) * 100)}% of ${judged(rule)}`
                      ),
                  },
                ]}
              />
              <p className="muted">A share is shown from {ENOUGH_VERDICTS} verdicts on. ICD never changes a rule by itself.</p>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
