import { Link } from "react-router";
import type { Alert } from "../api/c1";
import { listAlerts } from "../api/soc";
import { AlertSeverity } from "../components/AlertChips";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";

/** The API's page limit; an incident with more alerts says so. */
const MAX_ALERTS = 200;
/** A single moment still needs a mark that can be seen and pointed at. */
const MIN_WIDTH = 1.5;

/**
 * What was detected, in the order it happened, each alert drawn over the time of the incident.
 * The same facts are in the text of every row, so the drawing is never needed to understand it.
 */
export function AttackStory({ incidentId, labelled }: { incidentId: string; labelled: boolean }) {
  const { load, reload } = useLoad(
    (signal) => listAlerts({ incidentId, limit: MAX_ALERTS }, signal),
    "the alerts",
    incidentId,
  );
  return (
    <section className="box" aria-labelledby="story-heading">
      <h2 id="story-heading">What was detected</h2>
      {load.kind === "loading" && <PageState kind="loading" message="Loading the alerts…" />}
      {load.kind === "error" && <PageState kind="error" message={load.message} onRetry={reload} />}
      {load.kind === "ready" &&
        (load.data.items.length === 0 ? (
          <p className="muted">
            {labelled
              ? "No alert: the events come from a test dataset that labels its own attacks. ICD's rules did not detect them."
              : "No alert is linked to this incident."}
          </p>
        ) : (
          <Rows alerts={load.data.items} total={load.data.total} />
        ))}
    </section>
  );
}

function Rows({ alerts, total }: { alerts: Alert[]; total: number }) {
  const time = (iso: string) => Date.parse(iso);
  const rows = [...alerts].sort((a, b) => time(a.first_event_at) - time(b.first_event_at));
  const start = Math.min(...rows.map((a) => time(a.first_event_at)));
  const end = Math.max(...rows.map((a) => time(a.last_event_at)));
  const span = Math.max(end - start, 1);
  return (
    <>
      <ol className="story">
        {rows.map((alert) => {
          const x = Math.min(((time(alert.first_event_at) - start) / span) * 100, 100 - MIN_WIDTH);
          const width = Math.max(((time(alert.last_event_at) - time(alert.first_event_at)) / span) * 100, MIN_WIDTH);
          const when = `${formatLocalDateTime(alert.first_event_at)} to ${formatLocalDateTime(alert.last_event_at).slice(11)}`;
          return (
            <li key={alert.alert_id} className="story__row">
              <div className="story__text">
                <Link to={`/alerts/${encodeURIComponent(alert.alert_id)}`}>{alert.title}</Link>
                <span className="cell-note">
                  <time dateTime={alert.first_event_at}>{formatLocalDateTime(alert.first_event_at)}</time>
                  {alert.attack_type && ` · ${alert.attack_type}`} · {alert.event_count}{" "}
                  {alert.event_count === 1 ? "event" : "events"}
                </span>
              </div>
              <AlertSeverity severity={alert.severity} />
              <svg className={`story__track story__track--${alert.severity}`} viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
                <title>{when}</title>
                <line x1="0" y1="5" x2="100" y2="5" />
                <rect x={x} y="1" width={Math.min(width, 100 - x)} height="8" />
              </svg>
            </li>
          );
        })}
      </ol>
      <p className="story__axis muted">
        <span>{formatLocalDateTime(new Date(start).toISOString())}</span>
        <span>{formatLocalDateTime(new Date(end).toISOString())}</span>
      </p>
      {total > alerts.length && (
        <p className="note">
          The {alerts.length} newest of {total} alerts are shown.
        </p>
      )}
    </>
  );
}
