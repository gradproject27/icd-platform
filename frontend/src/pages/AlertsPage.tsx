import { useState } from "react";
import { Link } from "react-router";
import type { Alert, Severity } from "../api/c1";
import { listAlerts } from "../api/soc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter, SelectFilter } from "../components/Filters";
import { Badge, Chips, Empty, PageHeader, Stat, StatRow } from "../components/Page";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { SavedViews } from "../components/SavedViews";
import { Segments } from "../components/Segments";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { DATASET_LABELS, DETECTED_BY_LABELS, ENTITY_LABELS, INCIDENT_STATUS_LABELS, PAGE_LABELS, SEVERITY_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

// Every alert that the detection rules or a source tool raised. An alert is a record and is never
// edited; the work happens on its incident.

const PAGE_SIZE = 50;
const SEVERITIES = Object.keys(SEVERITY_LABELS) as Severity[];
const SOURCES = ["icd_rule", "source_tool"] as const;

const entityText = (alert: Alert) => Object.values(alert.entities).filter(Boolean).join(" · ") || "-";

export function AlertsPage() {
  const { hours, label } = useTimeWindow();
  const filters = useUrlFilters();
  const severity = oneOf(filters.get("severity"), SEVERITIES);
  const source = oneOf(filters.get("source"), SOURCES);
  const expected = oneOf(filters.get("expected"), ["yes", "no"] as const);
  const sort = filters.get("sort") === "severity" ? "severity" : "newest";
  const ruleId = filters.get("rule");
  const technique = filters.get("technique");
  const q = filters.get("q");
  const query = { severity, source, sort, ruleId, technique, expected, q, hours, limit: PAGE_SIZE, offset: filters.offset } as const;
  const { load, reload } = useLoad((signal) => listAlerts(query, signal), "the alerts", JSON.stringify(query));
  const [open, setOpen] = useState<Alert | null>(null);
  const filtered = Boolean(severity || source || ruleId || technique || expected || q || hours);
  const counts = load.kind === "ready" ? load.data.by_severity : undefined;

  return (
    <section>
      <PageHeader title={PAGE_LABELS.alerts} actions={<Segments label="View" items={[["/entities", "Entities"], ["/alerts", "Alerts"]]} current="/alerts" />}>
        What the <Link to="/rules">detection rules</Link> and the connected security tools found in your logs. {label}.
      </PageHeader>
      {load.kind === "ready" && counts && (
        <StatRow>
          <Stat label="Alerts" value={load.data.total} note={filtered ? "With these filters" : "All"} tone="accent" />
          <Stat label="Critical and high" value={(counts.critical ?? 0) + (counts.high ?? 0)} note="Before the severity filter" tone="bad" />
          <Stat label="Expected" value={load.data.expected} note="Explained by your team" to="/expected-activity" />
        </StatRow>
      )}
      <SavedViews page="alerts" query={filters.query} onOpen={filters.open} />
      <div className="toolbar">
        <SearchFilter name="Find alerts" label="Title, host, IP or user" value={q} onSearch={(text) => filters.set("q", text)} />
        <SelectFilter label="Found by" value={source ?? ""} options={SOURCES.map((value) => [value, DETECTED_BY_LABELS[value]] as const)} onChange={(value) => filters.set("source", value)} />
        <SelectFilter label="Expected activity" value={expected ?? ""} all="Show it" options={[["no", "Leave it out"], ["yes", "Only that"]]} onChange={(value) => filters.set("expected", value)} />
        <SelectFilter label="Order" value={sort === "newest" ? "" : sort} all="Newest first" options={[["severity", "Most serious first"]]} onChange={(value) => filters.set("sort", value)} />
        {ruleId && (
          <button type="button" className="filter-tag" onClick={() => filters.set("rule", null)} aria-label="Show all rules">
            Rule <code>{ruleId}</code> ×
          </button>
        )}
        {technique && (
          <button type="button" className="filter-tag" onClick={() => filters.set("technique", null)} aria-label="Show all techniques">
            Technique <code>{technique}</code> ×
          </button>
        )}
      </div>
      <Chips
        label="Severity"
        value={severity ?? ""}
        options={[["", "All severities"], ...SEVERITIES.map((value) => [value, SEVERITY_LABELS[value], counts?.[value] ?? (counts ? 0 : undefined)] as const)]}
        onChange={(value) => filters.set("severity", value)}
      />

      {load.kind === "loading" && <PageState kind="loading" message="Loading alerts…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" && load.data.total === 0 && (
        filtered ? (
          <Empty title="No alerts match these filters."><button type="button" onClick={filters.clear}>Clear the filters</button>{hours && <p>The time range in the top bar applies too: {label.toLowerCase()}.</p>}</Empty>
        ) : (
          <PageState
            kind="empty"
            message="No alerts yet. The rules read Linux sign-in logs, web access logs, Windows events, Wazuh alerts, FortiGate firewall logs and Suricata alerts. Test datasets raise incidents from their labels, not alerts."
          />
        )
      )}
      {load.kind === "ready" && load.data.items.length > 0 && (
        <div className={open ? "with-panel with-panel--open" : "with-panel"}>
          <div>
            <DataTable
              caption="Alerts"
              className="alert-table"
              rows={load.data.items}
              rowKey={(alert) => alert.alert_id}
              onRowActivate={setOpen}
              columns={
                [
                  { key: "severity", header: "Severity", renderCell: (alert) => <AlertSeverity severity={alert.severity} /> },
                  {
                    key: "title",
                    header: "Alert",
                    rowHeader: true,
                    renderCell: (alert) => (
                      <>
                        <Link to={`/alerts/${encodeURIComponent(alert.alert_id)}`}>{alert.title}</Link>
                        <span className="cell-note">
                          {alert.technique_id && <Badge tone="violet">{alert.technique_id}</Badge>} {alert.expected_by != null && <Badge tone="cyan">Expected</Badge>}{" "}
                          {DETECTED_BY_LABELS[alert.source]}
                        </span>
                      </>
                    ),
                  },
                  { key: "entities", header: "Where", renderCell: (alert) => <span className="mono">{entityText(alert)}</span> },
                  { key: "time", header: "Last seen", renderCell: (alert) => <RelativeAbsoluteTime iso={alert.last_event_at} /> },
                  { key: "events", header: "Events", renderCell: (alert) => <span className="num">{alert.event_count}</span> },
                  {
                    key: "incident",
                    header: "Incident",
                    renderCell: (alert) =>
                      alert.incident_id ? (
                        <>
                          <Link className="mono" to={`/incidents/${encodeURIComponent(alert.incident_id)}`}>{alert.incident_id}</Link>
                          {alert.incident_status && <span className="cell-note">{INCIDENT_STATUS_LABELS[alert.incident_status]}</span>}
                        </>
                      ) : (
                        "-"
                      ),
                  },
                ] satisfies DataTableColumn<Alert>[]
              }
            />
            <Pager total={load.data.total} limit={PAGE_SIZE} offset={filters.offset} what="alerts" onOffset={(value) => filters.set("offset", value ? String(value) : null)} />
          </div>
          {open && <AlertPanel alert={open} onClose={() => setOpen(null)} />}
        </div>
      )}
    </section>
  );
}

/** The chosen alert beside the list, so that a queue can be read without leaving it. */
function AlertPanel({ alert, onClose }: { alert: Alert; onClose: () => void }) {
  const mayExplain = can(useCurrentUser(), "detection.manage");
  const entities = Object.entries(alert.entities).filter((entry): entry is [string, string] => Boolean(entry[1]));
  const [field, value] = entities.find(([name]) => name === "src_ip") ?? entities[0] ?? [];
  return (
    <aside className="side-panel" aria-label="Chosen alert">
      <header className="side-panel__head">
        <h2>{alert.title}</h2>
        <button type="button" className="button--quiet" onClick={onClose}>Close</button>
      </header>
      <p><AlertSeverity severity={alert.severity} /> {alert.technique_id && <Badge tone="violet">{alert.technique_id}</Badge>}</p>
      <dl className="facts">
        {entities.map(([name, text]) => (
          <div key={name} className="facts__row"><dt>{ENTITY_LABELS[name] ?? name}</dt><dd className="mono">{text}</dd></div>
        ))}
        <dt>Events</dt>
        <dd>{alert.event_count}</dd>
        <dt>First</dt>
        <dd>{formatLocalDateTime(alert.first_event_at)}</dd>
        <dt>Last</dt>
        <dd>{formatLocalDateTime(alert.last_event_at)}</dd>
        <dt>Detection confidence</dt>
        <dd>{Math.round(alert.confidence * 100)}%</dd>
        <dt>Log source</dt>
        <dd>{DATASET_LABELS[alert.dataset_id]}</dd>
        <dt>Rule</dt>
        <dd>{alert.source === "icd_rule" ? <Link to={`/rules/${encodeURIComponent(alert.rule_id)}`}>{alert.rule_id}</Link> : alert.rule_id} v{alert.rule_version}</dd>
      </dl>
      {alert.expected_by != null && <p className="note">Your team explained this activity. <Link to="/expected-activity">See why</Link>.</p>}
      <div className="side-panel__actions">
        {alert.incident_id && <Link className="button button--primary" to={`/incidents/${encodeURIComponent(alert.incident_id)}`}>Investigate the incident</Link>}
        <Link className="button" to={`/alerts/${encodeURIComponent(alert.alert_id)}`}>Why it was raised</Link>
        {mayExplain && field && value && alert.expected_by == null && (
          <Link className="button" to={`/expected-activity?${new URLSearchParams({ field, value, ...(alert.source === "icd_rule" ? { rule: alert.rule_id } : {}) })}`}>Mark as expected</Link>
        )}
      </div>
    </aside>
  );
}
