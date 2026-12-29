import { Link } from "react-router";
import type { DetectionRule } from "../api/c1";
import { getRules } from "../api/soc";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageState } from "../components/PageState";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { useLoad } from "../hooks/useLoad";

/** What ICD can detect, and just as much what it cannot. Read-only: rules change with a release. */
export function RulesPage() {
  const { load, reload } = useLoad(getRules, "the detection rules");
  return (
    <section>
      <h1>Detection rules</h1>
      <p>
        ICD raises an alert only for what is on this list. Rules are fixed and versioned: a change is reviewed and tested
        like any other change of the product.
      </p>
      {load.kind === "loading" && <PageState kind="loading" message="Loading the rules…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && (
        <>
          <DataTable
            caption="Detection rules"
            rows={load.data.items}
            rowKey={(rule) => rule.rule_id}
            columns={
              [
                {
                  key: "rule",
                  header: "Rule",
                  rowHeader: true,
                  renderCell: (rule) => (
                    <>
                      {rule.title}
                      <div className="cell-note">{rule.description}</div>
                    </>
                  ),
                },
                { key: "severity", header: "Severity", renderCell: (rule) => <AlertSeverity severity={rule.severity} /> },
                {
                  key: "technique",
                  header: "ATT&CK technique",
                  renderCell: (rule) => `${rule.attack_type} (${rule.technique_id})`,
                },
                { key: "sources", header: "Reads", renderCell: (rule) => rule.sources.join(", ") },
                {
                  key: "alerts",
                  header: "Alerts",
                  renderCell: (rule) =>
                    rule.alert_count > 0 ? (
                      <Link to={`/alerts?rule=${encodeURIComponent(rule.rule_id)}`} aria-label={`${rule.alert_count} alerts of ${rule.title}`}>
                        {rule.alert_count}
                      </Link>
                    ) : (
                      0
                    ),
                },
                {
                  key: "last",
                  header: "Last",
                  renderCell: (rule) => (rule.last_alert_at ? <RelativeAbsoluteTime iso={rule.last_alert_at} /> : "Never"),
                },
              ] satisfies DataTableColumn<DetectionRule>[]
            }
          />
          <p className="muted">
            {load.data.items.length} rules, version {load.data.config_version}, fingerprint{" "}
            <code title={load.data.sha256}>{load.data.sha256.slice(0, 16)}</code>. Every alert keeps the version and
            fingerprint that raised it.
          </p>
        </>
      )}
    </section>
  );
}
