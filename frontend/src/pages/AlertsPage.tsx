import { Link, useNavigate } from "react-router";
import type { Alert } from "../api/c1";
import { listAlerts } from "../api/soc";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter, SelectFilter } from "../components/Filters";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { DETECTED_BY_LABELS, INCIDENT_STATUS_LABELS, SEVERITY_LABELS } from "../labels";
import type { Severity } from "../api/c1";

// Every alert that the detection rules or a source tool raised. An alert is a record and is never
// edited; the work happens on its incident.

const PAGE_SIZE = 50;
const SEVERITIES = Object.keys(SEVERITY_LABELS) as Severity[];
const SOURCES = ["icd_rule", "source_tool"] as const;

const entityText = (alert: Alert) =>
  Object.values(alert.entities).filter(Boolean).join(" · ") || "-";

export function AlertsPage() {
  const navigate = useNavigate();
  const filters = useUrlFilters();
  const severity = oneOf(filters.get("severity"), SEVERITIES);
  const source = oneOf(filters.get("source"), SOURCES);
  const sort = filters.get("sort") === "severity" ? "severity" : "newest";
  const ruleId = filters.get("rule");
  const q = filters.get("q");
  const query = { severity, source, sort, ruleId, q, limit: PAGE_SIZE, offset: filters.offset } as const;
  const { load, reload } = useLoad((signal) => listAlerts(query, signal), "the alerts", JSON.stringify(query));
  const filtered = Boolean(severity || source || ruleId || q);

  return (
    <section>
      <h1>Alerts</h1>
      <p>
        What the <Link to="/rules">detection rules</Link> and the connected security tools found in your logs. Open the
        incident to investigate.
      </p>
      <div className="filters">
        <SearchFilter name="Find alerts" label="Title, host, IP or user" value={q} onSearch={(text) => filters.set("q", text)} />
        <SelectFilter
          label="Severity"
          value={severity ?? ""}
          options={SEVERITIES.map((value) => [value, SEVERITY_LABELS[value]] as const)}
          onChange={(value) => filters.set("severity", value)}
        />
        <SelectFilter
          label="Found by"
          value={source ?? ""}
          options={SOURCES.map((value) => [value, DETECTED_BY_LABELS[value]] as const)}
          onChange={(value) => filters.set("source", value)}
        />
        <SelectFilter
          label="Order"
          value={sort === "newest" ? "" : sort}
          all="Newest first"
          options={[["severity", "Most serious first"]]}
          onChange={(value) => filters.set("sort", value)}
        />
        {ruleId && (
          <p>
            Rule <code>{ruleId}</code>{" "}
            <button type="button" onClick={() => filters.set("rule", null)}>
              Show all rules
            </button>
          </p>
        )}
      </div>

      {load.kind === "loading" && <PageState kind="loading" message="Loading alerts…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.data.total === 0 && (
        filtered ? (
          <PageState kind="empty" message="No alerts match these filters." />
        ) : (
          <PageState
            kind="empty"
            message="No alerts yet. The rules read Linux sign-in logs, web access logs, Windows events and Wazuh alerts. Test datasets raise incidents from their labels, not alerts."
          />
        )
      )}
      {load.kind === "ready" && load.data.items.length > 0 && (
        <>
          <DataTable
            caption="Alerts"
            className="alert-table"
            rows={load.data.items}
            rowKey={(alert) => alert.alert_id}
            onRowActivate={(alert) => navigate(`/alerts/${encodeURIComponent(alert.alert_id)}`)}
            columns={
              [
                { key: "severity", header: "Severity", renderCell: (alert) => <AlertSeverity severity={alert.severity} /> },
                {
                  key: "title",
                  header: "Alert",
                  rowHeader: true,
                  renderCell: (alert) => <Link to={`/alerts/${encodeURIComponent(alert.alert_id)}`}>{alert.title}</Link>,
                },
                { key: "entities", header: "Where", renderCell: (alert) => <span className="mono">{entityText(alert)}</span> },
                { key: "time", header: "Last seen", renderCell: (alert) => <RelativeAbsoluteTime iso={alert.last_event_at} /> },
                { key: "events", header: "Events", renderCell: (alert) => <span className="num">{alert.event_count}</span> },
                { key: "source", header: "Found by", renderCell: (alert) => DETECTED_BY_LABELS[alert.source] },
                {
                  key: "incident",
                  header: "Incident",
                  renderCell: (alert) =>
                    alert.incident_id ? (
                      <>
                        <Link className="mono" to={`/incidents/${encodeURIComponent(alert.incident_id)}`}>
                          {alert.incident_id}
                        </Link>
                        {alert.incident_status && (
                          <span className="muted"> {INCIDENT_STATUS_LABELS[alert.incident_status]}</span>
                        )}
                      </>
                    ) : (
                      "-"
                    ),
                },
              ] satisfies DataTableColumn<Alert>[]
            }
          />
          <Pager
            total={load.data.total}
            limit={PAGE_SIZE}
            offset={filters.offset}
            what="alerts"
            onOffset={(value) => filters.set("offset", value ? String(value) : null)}
          />
        </>
      )}
    </section>
  );
}
