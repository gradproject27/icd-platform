import { Link, useParams } from "react-router";
import { AlertSeverity } from "../components/AlertChips";
import { Badge, Card, Empty, Loaded, PageHeader } from "../components/Page";
import { minutesText } from "../components/duration";
import { formatLocalDateTime } from "../countdown/clock";
import { DATASET_LABELS } from "../labels";
import { isOn, useRules } from "../soc/rules";

export function RuleDetailPage() {
  const { ruleId = "" } = useParams();
  const { load, reload } = useRules();
  return (
    <Loaded load={load} reload={reload} what="the rule">
      {({ items, config_version }) => {
        const rule = items.find((item) => item.rule_id === ruleId);
        if (!rule) return <Empty title={`There is no rule ${ruleId}`}><Link to="/rules">All rules</Link></Empty>;
        const on = isOn(rule);
        return (
          <section>
            <PageHeader
              title={rule.title}
              actions={
                <>
                  <Link className="button" to={`/evaluate?rule=${encodeURIComponent(rule.rule_id)}`}>Try it on history</Link>
                  <Link className="button" to={`/alerts?rule=${encodeURIComponent(rule.rule_id)}`}>Its alerts ({rule.alert_count})</Link>
                </>
              }
            >
              {rule.description}
            </PageHeader>
            <p className="rule-card__facts">
              <AlertSeverity severity={rule.severity} /> <Badge tone={on ? "ok" : "warn"}>{on ? "Active" : "Switched off"}</Badge>{" "}
              <Badge tone="violet">{rule.technique_id}</Badge>
            </p>
            <div className="card-grid">
              <Card title="When it raises an alert">
                <dl className="facts">
                  <dt>Events needed</dt>
                  <dd>{rule.min_events}</dd>
                  <dt>Within</dt>
                  <dd>{rule.window_minutes ? minutesText(rule.window_minutes) : "Each event by itself"}</dd>
                  <dt>Reads</dt>
                  <dd>{rule.sources.map((source) => (DATASET_LABELS as Record<string, string>)[source] ?? source).join(", ")}</dd>
                  <dt>ATT&CK technique</dt>
                  <dd>{rule.technique_id}, {rule.attack_type}</dd>
                  <dt>Detection confidence</dt>
                  <dd>{Math.round(rule.confidence * 100)}%</dd>
                  <dt>Rule and version</dt>
                  <dd><code>{rule.rule_id}</code> version {rule.version}, set {config_version}</dd>
                </dl>
                <p className="card__note">Detection confidence is set by the rule. It is neither the confidence of the evidence nor the risk of an incident.</p>
              </Card>
              <Card title="What to do">
                <h3>First steps</h3>
                <p>{rule.advice}</p>
                <h3>When it is wrong</h3>
                <p>{rule.false_positives}</p>
              </Card>
            </div>
            {rule.state?.changed_by && rule.state.changed_at && (
              <p className="note">
                {on ? "Switched on" : "Switched off"} by {rule.state.changed_by}, {formatLocalDateTime(rule.state.changed_at)}: {rule.state.reason}
              </p>
            )}
          </section>
        );
      }}
    </Loaded>
  );
}
