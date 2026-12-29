import type { IncidentSummary } from "../api/proposed";
import { RiskChip } from "../components/RiskChip";
import { DetectedBy, VerdictText } from "../components/AlertChips";
import { StatusChip } from "../components/StatusChip";
import { INCIDENT_STATUS_LABELS } from "../labels";
import { entitiesText, formatListTime, riskText } from "./format";

/**
 * The compact incident header shared by the detail, AI report and decision pages (D10). With
 * `chips` (the investigation workspace, SOC UI phase 5) the state and risk show as the same chips
 * as the incident queue; the text, the level and the score are the API's either way.
 */
export function IncidentHeader({ summary, chips = false }: { summary: IncidentSummary; chips?: boolean }) {
  const { incident } = summary;
  const status = incident.status ?? "new";
  const shownEntities = entitiesText(summary.entities);
  return (
    <dl className={chips ? "incident-header incident-header--chips" : "incident-header"} aria-label="Incident">
      <div>
        <dt>Incident</dt>
        <dd className={chips ? "mono" : undefined}>{incident.incident_id}</dd>
      </div>
      <div>
        <dt>State</dt>
        <dd>{chips ? <StatusChip status={status} /> : INCIDENT_STATUS_LABELS[status]}</dd>
      </div>
      <div>
        <dt>Type</dt>
        <dd>{incident.incident_type ?? "Not classified"}</dd>
      </div>
      <div>
        <dt>Risk</dt>
        <dd>{chips ? <RiskChip risk={incident.risk} /> : riskText(incident)}</dd>
      </div>
      {chips && (
        <>
          <div>
            <dt>Owner</dt>
            <dd>{summary.assignee ?? "Nobody"}</dd>
          </div>
          <div>
            <dt>Verdict</dt>
            <dd>
              <VerdictText verdict={summary.verdict} />
            </dd>
          </div>
          <div>
            <dt>Found by</dt>
            <dd>
              <DetectedBy by={summary.detected_by} />
            </dd>
          </div>
          <div>
            <dt>Log files</dt>
            <dd>{summary.upload_count}</dd>
          </div>
        </>
      )}
      <div>
        <dt>First event</dt>
        <dd>
          <time dateTime={incident.first_event_at}>{formatListTime(incident.first_event_at)}</time>
        </dd>
      </div>
      <div>
        <dt>Last event</dt>
        <dd>
          <time dateTime={incident.last_event_at}>{formatListTime(incident.last_event_at)}</time>
        </dd>
      </div>
      <div>
        <dt>Entities</dt>
        <dd title={shownEntities.title}>{shownEntities.text}</dd>
      </div>
    </dl>
  );
}
