import { useState } from "react";
import { useLocation, useParams } from "react-router";
import type { AnalysisReport, Incident } from "../api/contracts";
import { ApiError } from "../api/errors";
import type { ConfidenceEvidence } from "../api/c1";
import { getEvaluation, getIncidentEvents, getKeyFacts, getOriginalRecord, getReport } from "../api/incidents";
import type { IncidentEventItem, IncidentKeyFacts, OriginalRecord } from "../api/proposed";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { EventId } from "../components/EventRef";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { Assessment } from "../incidents/Assessment";
import { AttackStory } from "../incidents/AttackStory";
import { CasePanel } from "../incidents/CasePanel";
import { CloseIncident } from "../incidents/CloseIncident";
import { IncidentWorkspace, WorkspaceContext } from "../incidents/IncidentWorkspace";
import { KeyFacts } from "../incidents/KeyFacts";
import { KnownContext } from "../incidents/KnownContext";
import { RelatedIncidents } from "../incidents/RelatedIncidents";
import { RiskAndConfidence } from "../incidents/RiskAndConfidence";
import { RiskAfterResponse } from "../incidents/RiskAfterResponse";
import { RiskRating } from "../incidents/RiskRating";
import { useIncident } from "../incidents/useIncident";
import { RISK_FLAG_LABELS } from "../labels";

// Incident detail (wireframes.md 4.4): why the events were grouped and what sets the risk score.
// Everything is read from the API as stored: C3's correlation and risk, C1's events, the
// uploaded line for each event. Nothing is computed here.

/** An incident can hold 500 events: the page reads them 100 at a time. */
const EVENTS_PAGE = 100;

interface Detail {
  events: IncidentEventItem[];
  eventTotal: number;
  evaluation: ConfidenceEvidence | null;
  report: AnalysisReport | null;
  facts: IncidentKeyFacts | null;
}

/** `cited`: an event the link points at, which has to be on the page wherever it is in the list. */
async function loadDetail(incidentId: string, cited: string | null, signal: AbortSignal): Promise<Detail> {
  const [first, report, facts, evaluation] = await Promise.all([
    getIncidentEvents(incidentId, signal, { limit: EVENTS_PAGE, offset: 0 }),
    // The report only adds the risk justification here; a failed read must not hide the incident.
    getReport(incidentId, signal).catch(() => null),
    // Key facts (P1) are a summary of the events below; without them the page still works.
    getKeyFacts(incidentId, signal).catch(() => null),
    getEvaluation(incidentId, signal).catch(() => null),
  ]);
  const found = cited === null || first.items.some(({ event }) => event.event_id === cited);
  const events = found || first.items.length >= first.total ? first : await getIncidentEvents(incidentId, signal);
  return { events: events.items, eventTotal: events.total, report, facts, evaluation };
}

const dash = (value: string | null | undefined) => (value === null || value === undefined || value === "" ? "-" : value);

export function IncidentDetailPage() {
  const { incidentId = "" } = useParams();
  return <IncidentDetail key={incidentId} incidentId={incidentId} />;
}

function IncidentDetail({ incidentId }: { incidentId: string }) {
  const { hash } = useLocation();
  const highlighted = hash.startsWith("#event-") ? decodeURIComponent(hash.slice("#event-".length)) : null;
  const { load, retry, refresh } = useIncident(incidentId, (signal) => loadDetail(incidentId, highlighted, signal));
  const title = `Incident ${incidentId}`;

  if (load.kind !== "ready") {
    return (
      <IncidentWorkspace incidentId={incidentId} title={title} current="detail">
        {load.kind === "loading" ? (
          <PageState kind="loading" message="Loading incident…" />
        ) : load.kind === "not_found" ? (
          <PageState kind="error" message={`Incident ${incidentId} was not found.`} />
        ) : (
          <PageState kind="error" message={load.message} onRetry={retry} />
        )}
      </IncidentWorkspace>
    );
  }

  const { summary, stub, extra } = load;
  const { incident } = summary;

  return (
    <IncidentWorkspace incidentId={incidentId} title={title} current="detail" status={incident.status}>
      <WorkspaceContext summary={summary} stub={stub} />
      <CloseIncident incidentId={incidentId} status={incident.status} verdict={summary.verdict} onChanged={retry} />
      <RiskAndConfidence incident={incident} confidence={incident.confidence} />
      <div className="workspace__grid">
        <div className="workspace__aside">
          <CasePanel incidentId={incidentId} status={incident.status} onChanged={refresh} />
          <KnownContext incidentId={incidentId} />
          <KeyFacts incidentId={incidentId} facts={extra.facts} />
          <RelatedIncidents incidentId={incidentId} />
        </div>
        <div className="workspace__main">
          <AttackStory incidentId={incidentId} labelled={summary.detected_by.includes("dataset_label")} />
          <RiskBox incident={incident} justification={extra.report?.risk_justification ?? null} />
          <RiskAfterResponse incidentId={incidentId} status={incident.status ?? ""} />
          <Assessment evidence={extra.evaluation} />
          <EventTimeline incidentId={incidentId} firstEvents={extra.events} total={extra.eventTotal} highlighted={highlighted} onRetry={retry} />
        </div>
      </div>
    </IncidentWorkspace>
  );
}

function RiskBox({ incident, justification }: { incident: Incident; justification: string | null }) {
  const { risk } = incident;
  return (
    <section className="box" aria-labelledby="risk-heading">
      <h2 id="risk-heading">Risk</h2>
      {risk === null || risk === undefined ? (
        <p>Risk not scored yet. The risk engine computes it when the incident is created or updated.</p>
      ) : (
        <>
          <p>Score computed by the risk engine; justification written by the AI.</p>
          {risk.nist ? (
            <RiskRating risk={risk} nist={risk.nist} />
          ) : (
            <table className="factor-table">
              <caption>Factors</caption>
              <thead>
                <tr>
                  <th scope="col">Factor</th>
                  <th scope="col">Value</th>
                  <th scope="col">Weight</th>
                  <th scope="col">Contribution</th>
                  <th scope="col">Reason</th>
                </tr>
              </thead>
              <tbody>
                {risk.factors.map((factor) => (
                  <tr key={factor.name}>
                    <th scope="row">{factor.name}</th>
                    <td>{factor.value.toFixed(2)}</td>
                    <td>{factor.weight.toFixed(2)}</td>
                    <td>{factor.contribution.toFixed(1)}</td>
                    <td>{dash(factor.reason)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {risk.top_contributors && risk.top_contributors.length > 0 && (
            <>
              <h3>Strongest evidence</h3>
              <ul>
                {risk.top_contributors.map((item) => (
                  <li key={item.event_id}>
                    {item.technique} (<EventId id={item.event_id} />): {item.reason}
                  </li>
                ))}
              </ul>
            </>
          )}
          {!risk.nist && risk.flags && risk.flags.length > 0 && (
            <p>Assumptions: {risk.flags.map((flag) => RISK_FLAG_LABELS[flag]).join(", ")}</p>
          )}
          <p>Justification: {justification ?? "Not determined"}</p>
          <p className="muted">
            Configuration {risk.config_version}, computed{" "}
            <time dateTime={risk.computed_at}>{formatLocalDateTime(risk.computed_at)}</time>
          </p>
        </>
      )}
    </section>
  );
}

interface TimelineProps {
  incidentId: string;
  firstEvents: IncidentEventItem[];
  total: number;
  highlighted: string | null;
  onRetry: () => void;
}

/** Related events as a timeline, oldest first, each with its original record on request. */
function EventTimeline({ incidentId, firstEvents, total, highlighted, onRetry }: TimelineProps) {
  const [more, setMore] = useState<IncidentEventItem[]>([]);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const events = [...firstEvents, ...more];
  const readMore = () => {
    setReading(true);
    setError(null);
    getIncidentEvents(incidentId, undefined, { limit: EVENTS_PAGE, offset: events.length })
      .then(
        (page) => setMore((before) => [...before, ...page.items]),
        (cause: unknown) => setError(cause instanceof ApiError ? cause.message : "Unexpected error."),
      )
      .finally(() => setReading(false));
  };
  if (events.length === 0) {
    return (
      <section className="box" aria-labelledby="events-heading">
        <h2 id="events-heading">Related events (0)</h2>
        <PageState kind="error" message="No related events to show." onRetry={onRetry} />
      </section>
    );
  }
  const start = Date.parse(events[0]?.event.timestamp ?? "");
  return (
    <section className="box" aria-labelledby="events-heading">
      <h2 id="events-heading">Related events ({total})</h2>
      <p className="muted">Oldest first. Context events share an entity in the window and are never treated as flagged.</p>
      <ol className="timeline" aria-label="Event timeline">
        {events.map((item) => (
          <TimelineEvent
            key={item.event.event_id}
            incidentId={incidentId}
            item={item}
            offsetSeconds={(Date.parse(item.event.timestamp) - start) / 1000}
            highlighted={item.event.event_id === highlighted}
          />
        ))}
      </ol>
      {events.length < total && (
        <p>
          Showing {events.length} of {total}.{" "}
          <button type="button" onClick={readMore} disabled={reading}>
            {reading ? "Loading…" : `Show ${Math.min(EVENTS_PAGE, total - events.length)} more`}
          </button>
        </p>
      )}
      {error && <p role="alert">Could not read more events. {error}</p>}
    </section>
  );
}

function offsetText(seconds: number): string {
  if (seconds <= 0) return "start";
  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  return minutes > 0 ? `+${minutes} min ${rest} s` : `+${rest} s`;
}

type Original = { kind: "closed" } | { kind: "loading" } | { kind: "error"; message: string } | { kind: "shown"; record: OriginalRecord };

function TimelineEvent({
  incidentId,
  item,
  offsetSeconds,
  highlighted,
}: {
  incidentId: string;
  item: IncidentEventItem;
  offsetSeconds: number;
  highlighted: boolean;
}) {
  const { event, role, link_keys } = item;
  const detections = event.detections ?? [];
  const current = useCurrentUser();
  const mayReadRaw = current.kind !== "known" || can(current, "incidents.read_raw");
  const [original, setOriginal] = useState<Original>({ kind: "closed" });
  const label = event.label.attack_type ? `${event.label.status}, ${event.label.attack_type}` : event.label.status;

  const toggleOriginal = () => {
    if (original.kind === "shown" || original.kind === "error") {
      setOriginal({ kind: "closed" });
      return;
    }
    setOriginal({ kind: "loading" });
    getOriginalRecord(incidentId, event.event_id).then(
      (record) => setOriginal({ kind: "shown", record }),
      (error: unknown) =>
        setOriginal({
          kind: "error",
          message: error instanceof ApiError ? error.message : "Could not read the original record.",
        }),
    );
  };

  return (
    <li id={`event-${event.event_id}`} className={`timeline__item timeline__item--${role}${highlighted ? " timeline__item--highlighted" : ""}`}>
      <div className="timeline__when">
        {highlighted && <span aria-label="Cited event">&gt; </span>}
        <time dateTime={event.timestamp}>{formatLocalDateTime(event.timestamp).slice(11)}</time>{" "}
        <span className="muted">{offsetText(offsetSeconds)}</span>
      </div>
      <div className="timeline__body">
        <p>
          <strong className="role">{role === "flagged" ? "FLAGGED" : "context"}</strong> <EventId id={event.event_id} /> ·{" "}
          {event.event_type} · Linked by {link_keys.length > 0 ? link_keys.join(", ") : "(first)"}
        </p>
        <p>{event.summary}</p>
        <dl className="event-fields">
          <div>
            <dt>Host</dt>
            <dd>{dash(event.host)}</dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd>{dash(event.src_ip)}</dd>
          </div>
          <div>
            <dt>Destination</dt>
            <dd>{dash(event.dst_ip)}</dd>
          </div>
          <div>
            <dt>User</dt>
            <dd>{dash(event.user)}</dd>
          </div>
          {detections.length > 0 && (
            <div>
              <dt>Detected by</dt>
              <dd>{detections.map((found) => found.title).join("; ")}</dd>
            </div>
          )}
          {event.label.status !== "unlabelled" && (
            <div>
              <dt>Dataset label</dt>
              <dd>{label}</dd>
            </div>
          )}
          <div>
            <dt>Record</dt>
            <dd>{event.provenance.record_ref}</dd>
          </div>
        </dl>
        {mayReadRaw && (
          <button type="button" className="link-button" onClick={toggleOriginal} aria-expanded={original.kind === "shown"}>
            {original.kind === "shown" ? "Hide original record" : "Show original record"}
          </button>
        )}
        {original.kind === "loading" && <p role="status">Reading the original record…</p>}
        {original.kind === "error" && <p role="alert">{original.message}</p>}
        {original.kind === "shown" && (
          <pre className="original-record" aria-label={`Original record ${original.record.record_ref}`}>
            {original.record.line}
          </pre>
        )}
      </div>
    </li>
  );
}
