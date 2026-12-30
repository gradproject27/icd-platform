import { useState, type ReactNode } from "react";
import { useParams } from "react-router";
import type { Alert, ReportExport, Verdict } from "../api/c1";
import type { AnalysisReport, AuditRecord, Event, Incident, ResponseAction } from "../api/contracts";
import { exportReport } from "../api/soc";
import { getGrcRecord } from "../api/grc";
import { rolesText, rolesWith } from "../auth/roles";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { PageState } from "../components/PageState";
import { formatLocalDateTime } from "../countdown/clock";
import { download } from "../download";
import { reasonOf } from "../hooks/useLoad";
import { IncidentWorkspace } from "../incidents/IncidentWorkspace";
import {
  ACTION_STATE_LABELS,
  AUDIT_EVENT_LABELS,
  DETECTED_BY_LABELS,
  INCIDENT_STATUS_LABELS,
  RISK_LEVEL_LABELS,
  ROLE_LABELS,
  SCENARIO_LABELS,
  SEVERITY_LABELS,
  VERDICT_LABELS,
} from "../labels";

// The incident report for people outside ICD: printed, or as a JSON file. The server builds the
// file from stored records and records its SHA-256 and who exported it; this page only shows it.

/** The part of icd-incident-report-1 (backend/app/cases/report.py) that the page shows. */
interface Story {
  generated_at: string;
  generated_by: string;
  limits: string[];
  incident: Incident & { flagged_events: number; context_events: number };
  source: { file: string; dataset_id: string; sha256: string; received_at: string };
  alerts: Alert[];
  alerts_missing_reason: string | null;
  events: Event[];
  analysis: AnalysisReport | null;
  analysis_missing_reason: string | null;
  response_actions: ResponseAction[];
  case: {
    assignee: string | null;
    verdict: Verdict | null;
    verdict_reason: string | null;
    verdict_by: string | null;
    notes: { author: string; created_at: string; body: string }[];
  };
  audit: (AuditRecord & { chain_position: number | null })[];
}

type State = { kind: "idle" | "making" } | { kind: "error"; message: string } | { kind: "ready"; file: ReportExport; story: Story };

export function IncidentReportPage() {
  const { incidentId = "" } = useParams();
  return <ReportMaker key={incidentId} incidentId={incidentId} />;
}

function ReportMaker({ incidentId }: { incidentId: string }) {
  const allowed = can(useCurrentUser(), "incidents.export");
  const [state, setState] = useState<State>({ kind: "idle" });
  const make = () => {
    setState({ kind: "making" });
    exportReport(incidentId).then(
      (file) => setState({ kind: "ready", file, story: JSON.parse(file.content) as Story }),
      (cause: unknown) => setState({ kind: "error", message: `The report was not created. ${reasonOf(cause)}` }),
    );
  };
  const saveRecord = () => {
    getGrcRecord(incidentId).then(
      (record) => download(`${incidentId}-grc.json`, JSON.stringify(record, null, 2), "application/json"),
      (cause: unknown) => setState({ kind: "error", message: `The record was not created. ${reasonOf(cause)}` }),
    );
  };
  return (
    <IncidentWorkspace incidentId={incidentId} title={`Report of incident ${incidentId}`} current="case-report">
      {!allowed ? (
        <p className="note" role="note">
          Only the {rolesText(rolesWith("incidents.export"))} can export an incident.
        </p>
      ) : (
        <div className="box no-print">
          <p>
            The report holds everything ICD knows about the incident, with real host and account names. Creating it is
            recorded in the audit trail with your name and the file&apos;s fingerprint.
          </p>
          <div className="upload-actions">
            <button type="button" onClick={make} disabled={state.kind === "making"}>
              {state.kind === "making" ? "Creating the report…" : state.kind === "ready" ? "Create it again" : "Create the report"}
            </button>
            <button type="button" onClick={saveRecord}>Download the record for a GRC tool</button>
            {state.kind === "ready" && (
              <>
                <button type="button" onClick={() => window.print()}>
                  Print or save as PDF
                </button>
                <button type="button" onClick={() => download(state.file.filename, state.file.content, "application/json")}>
                  Download the JSON file
                </button>
              </>
            )}
          </div>
        </div>
      )}
      {state.kind === "error" && <PageState kind="error" message={state.message} onRetry={make} />}
      {state.kind === "ready" && <Paper story={state.story} sha256={state.file.sha256} />}
    </IncidentWorkspace>
  );
}

function Part({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={`paper-${id}`}>
      <h3 id={`paper-${id}`}>{title}</h3>
      {children}
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <table className="table table--compact">
      <thead>
        <tr>
          {head.map((text) => (
            <th key={text} scope="col">
              {text}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((cells, row) => (
          <tr key={row}>
            {cells.map((cell, column) => (
              <td key={column}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Paper({ story, sha256 }: { story: Story; sha256: string }) {
  const { incident, analysis, source } = story;
  const file = story.case;
  const time = formatLocalDateTime;
  return (
    <article className="paper" aria-label="Incident report">
      <h2>Incident {incident.incident_id}</h2>
      <p>
        {incident.incident_type ?? "Not classified"}, {INCIDENT_STATUS_LABELS[incident.status ?? "new"]}. From{" "}
        {time(incident.first_event_at)} to {time(incident.last_event_at)}.
      </p>
      <dl className="stacked-list">
        <dt>Verdict</dt>
        <dd>
          {file.verdict ? `${VERDICT_LABELS[file.verdict]}: ${file.verdict_reason} (${file.verdict_by})` : "None yet"}
        </dd>
        <dt>Owner</dt>
        <dd>{file.assignee ?? "Nobody"}</dd>
        <dt>Business risk, computed by rules</dt>
        <dd>
          {incident.risk
            ? `${RISK_LEVEL_LABELS[incident.risk.level]} ${incident.risk.score} of 100. ${incident.risk.factors.map((f) => f.reason).join(". ")}`
            : "Not scored"}
        </dd>
        <dt>Evidence confidence of the AI analysis</dt>
        <dd>{typeof incident.confidence === "number" ? `${Math.round(incident.confidence * 100)}%` : "Not available"}</dd>
        <dt>Source</dt>
        <dd>
          {source.file} ({source.dataset_id}), received {time(source.received_at)}, SHA-256 <code>{source.sha256}</code>
        </dd>
      </dl>

      <Part id="alerts" title={`What was detected (${story.alerts.length})`}>
        {story.alerts.length === 0 ? (
          <p>{story.alerts_missing_reason}</p>
        ) : (
          <Table
            head={["Time", "Alert", "Severity", "Technique", "Found by"]}
            rows={story.alerts.map((a) => [
              time(a.first_event_at),
              a.title,
              SEVERITY_LABELS[a.severity],
              a.technique_id ?? "-",
              DETECTED_BY_LABELS[a.source],
            ])}
          />
        )}
      </Part>

      <Part id="events" title={`Evidence (${incident.flagged_events} suspicious events)`}>
        {incident.flagged_events > story.events.length && <p>The first {story.events.length} are in the report.</p>}
        <Table
          head={["Time", "Event", "Host", "Source", "Account", "Log line"]}
          rows={story.events.map((e) => [
            time(e.timestamp),
            e.summary,
            e.host ?? "-",
            e.src_ip ?? "-",
            e.user ?? "-",
            e.provenance.record_ref,
          ])}
        />
      </Part>

      <Part id="ai" title="AI analysis (a draft for a person)">
        {analysis ? (
          <>
            <p>{analysis.summary}</p>
            <ul>
              {analysis.findings.map((finding, index) => (
                <li key={index}>
                  {finding.statement}{" "}
                  <span className="muted">
                    ({finding.category.replaceAll("_", " ")}; {(finding.cited_event_ids ?? []).length} events cited)
                  </span>
                </li>
              ))}
            </ul>
            <p className="muted">
              Model {analysis.model_id ?? "not recorded"}, prompt {analysis.prompt_version ?? "not recorded"}.
            </p>
          </>
        ) : (
          <p>{story.analysis_missing_reason}</p>
        )}
      </Part>

      <Part id="response" title="Response (simulated)">
        {story.response_actions.length === 0 ? (
          <p>No action was taken.</p>
        ) : (
          <Table
            head={["Time", "Action", "Outcome", "Decided by", "Why"]}
            rows={story.response_actions.map((a) => [
              time(a.executed_at ?? a.decided_at ?? a.proposed_at),
              SCENARIO_LABELS[a.scenario_id],
              ACTION_STATE_LABELS[a.state],
              a.decided_by ?? "system",
              a.comment ?? "-",
            ])}
          />
        )}
      </Part>

      <Part id="notes" title={`Notes (${file.notes.length})`}>
        {file.notes.length === 0 ? (
          <p>None.</p>
        ) : (
          <Table head={["Time", "Author", "Note"]} rows={file.notes.map((n) => [time(n.created_at), n.author, n.body])} />
        )}
      </Part>

      <Part id="audit" title={`History (${story.audit.length} audit records)`}>
        <Table
          head={["No.", "Time", "What", "Who"]}
          rows={story.audit.map((r) => [
            r.chain_position ?? "-",
            time(r.occurred_at),
            AUDIT_EVENT_LABELS[r.event_type],
            r.actor_role ? `${r.actor} (${ROLE_LABELS[r.actor_role]})` : r.actor,
          ])}
        />
      </Part>

      <Part id="limits" title="Limits of this report">
        <ul>
          {story.limits.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </Part>
      <p className="muted">
        Created {time(story.generated_at)} by {story.generated_by}. SHA-256 of the JSON file: <code>{sha256}</code>. An
        Auditor can check it on the page Audit log.
      </p>
    </article>
  );
}
