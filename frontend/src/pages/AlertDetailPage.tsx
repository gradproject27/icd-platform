import { Link, useParams } from "react-router";
import type { AlertDetail, AlertEvent } from "../api/c1";
import { getAlert } from "../api/soc";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { DETECTED_BY_LABELS, INCIDENT_STATUS_LABELS } from "../labels";

export function AlertDetailPage() {
  const { alertId = "" } = useParams();
  const { load, reload } = useLoad((signal) => getAlert(alertId, signal), `alert ${alertId}`, alertId);
  if (load.kind === "ready") return <Shown detail={load.data} />;
  return (
    <section>
      <h1>Alert</h1>
      {load.kind === "loading" ? (
        <PageState kind="loading" message="Loading the alert…" />
      ) : (
        <PageState kind="error" message={load.message} onRetry={load.notFound ? undefined : reload} />
      )}
    </section>
  );
}

function Shown({ detail: { alert, guidance, events, linked_event_count: linked } }: { detail: AlertDetail }) {
  const incidentUrl = alert.incident_id && `/incidents/${encodeURIComponent(alert.incident_id)}`;
  return (
    <section>
      <h1>{alert.title}</h1>
      <dl className="incident-header incident-header--chips" aria-label="Alert">
        <div>
          <dt>Severity</dt>
          <dd>
            <AlertSeverity severity={alert.severity} />
          </dd>
        </div>
        {Object.entries(alert.entities).map(([name, value]) => (
          <div key={name}>
            <dt>{{ host: "Host", src_ip: "Source address", user: "Account" }[name] ?? name}</dt>
            <dd className="mono">{value}</dd>
          </div>
        ))}
        <div>
          <dt>First and last event</dt>
          <dd>
            <span>
              <time dateTime={alert.first_event_at}>{formatLocalDateTime(alert.first_event_at)}</time>
              {alert.last_event_at !== alert.first_event_at && (
                <>
                  {" "}
                  to <time dateTime={alert.last_event_at}>{formatLocalDateTime(alert.last_event_at)}</time>
                </>
              )}
            </span>
          </dd>
        </div>
        <div>
          <dt>Incident</dt>
          <dd>
            {incidentUrl ? (
              <Link className="mono" to={incidentUrl}>
                {alert.incident_id}
              </Link>
            ) : (
              "None"
            )}
            {alert.incident_status && <span>&nbsp;{INCIDENT_STATUS_LABELS[alert.incident_status]}</span>}
          </dd>
        </div>
      </dl>

      <div className="workspace__grid">
        <div className="workspace__main">
          <section className="box" aria-labelledby="alert-why">
            <h2 id="alert-why">Why it was raised</h2>
            {guidance ? (
              <dl className="stacked-list">
                <dt>What the rule looks for</dt>
                <dd>{guidance.description}</dd>
                <dt>What to do</dt>
                <dd>{guidance.advice}</dd>
                <dt>When it is harmless</dt>
                <dd>{guidance.false_positives}</dd>
              </dl>
            ) : (
              <p>
                {alert.source === "source_tool"
                  ? "Another security tool raised this finding, so its reason is in that tool."
                  : "The rule has changed since this alert, so its present text is not shown here."}
              </p>
            )}
          </section>
          <section className="box" aria-labelledby="alert-events">
            <h2 id="alert-events">Evidence ({linked})</h2>
            {linked > events.length && <p className="note">The first {events.length} events are shown.</p>}
            <DataTable
              caption="Events of the alert"
              rows={events}
              rowKey={({ event }) => event.event_id}
              columns={
                [
                  {
                    key: "time",
                    header: "Time",
                    renderCell: ({ event }) => <time dateTime={event.timestamp}>{formatLocalDateTime(event.timestamp)}</time>,
                  },
                  { key: "what", header: "Event", renderCell: ({ event }) => event.summary },
                  { key: "host", header: "Host", renderCell: ({ event }) => event.host ?? "-" },
                  { key: "src", header: "Source", renderCell: ({ event }) => <span className="mono">{event.src_ip ?? "-"}</span> },
                  { key: "user", header: "Account", renderCell: ({ event }) => event.user ?? "-" },
                  {
                    key: "role",
                    header: "Role",
                    renderCell: ({ role }) => (role === "match" ? "Raised the alert" : "Happened before it"),
                  },
                  {
                    key: "record",
                    header: "Log line",
                    renderCell: ({ event }) =>
                      incidentUrl ? (
                        <Link className="mono" to={`${incidentUrl}#event-${encodeURIComponent(event.event_id)}`}>
                          {event.provenance.record_ref}
                        </Link>
                      ) : (
                        <span className="mono">{event.provenance.record_ref}</span>
                      ),
                  },
                ] satisfies DataTableColumn<AlertEvent>[]
              }
            />
          </section>
        </div>
        <div className="workspace__aside">
          <section className="box" aria-labelledby="alert-source">
            <h2 id="alert-source">Detection</h2>
            <dl className="stacked-list">
              <dt>Found by</dt>
              <dd>{DETECTED_BY_LABELS[alert.source]}</dd>
              <dt>Rule</dt>
              <dd>
                <Link className="mono" to={`/alerts?rule=${encodeURIComponent(alert.rule_id)}`}>
                  {alert.rule_id}
                </Link>{" "}
                version {alert.rule_version} ({alert.rules_config_version})
              </dd>
              <dt>ATT&amp;CK technique</dt>
              <dd>{alert.attack_type ? `${alert.attack_type} (${alert.technique_id})` : "Not mapped"}</dd>
              <dt>Trust in this rule</dt>
              <dd>
                {Math.round(alert.confidence * 100)}%{" "}
                <span className="muted">the judgement of the rule&apos;s author, not a measured rate</span>
              </dd>
            </dl>
          </section>
        </div>
      </div>
    </section>
  );
}
