import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { getAuditPage, verifyAudit } from "../api/audit";
import { checkExport } from "../api/soc";
import type { AuditPage, AuditVerification, ExportCheck } from "../api/c1";
import type { AuditEventType } from "../api/contracts";
import { ApiError } from "../api/errors";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { counted } from "../components/count";
import { NoticeLine, PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { csv, download } from "../download";
import { useAction } from "../hooks/useAction";
import { sha256OfFile } from "../upload/format";
import { formatLocalDateTime } from "../countdown/clock";
import { detailPairs } from "../incidents/audit";
import { AUDIT_EVENT_LABELS, AUDIT_RESULT_LABELS, ROLE_LABELS, PAGE_LABELS } from "../labels";

// The whole audit trail, newest first, and the check that nobody changed it (Auditor and
// Platform Administrator). The records of one incident are on the incident itself.

type Item = AuditPage["items"][number];
type Load = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; page: AuditPage };
type Check = { kind: "idle" | "running" } | { kind: "error"; message: string } | { kind: "done"; result: AuditVerification };

/** In the contract, but nothing writes them: status_changed records what happens to an incident. */
const NEVER_WRITTEN: AuditEventType[] = ["incident.created", "incident.updated", "response_window.reminder"];
const EVENT_TYPES = (Object.keys(AUDIT_EVENT_LABELS) as AuditEventType[]).filter((type) => !NEVER_WRITTEN.includes(type)).sort((a, b) =>
  AUDIT_EVENT_LABELS[a].localeCompare(AUDIT_EVENT_LABELS[b]),
);
const EXPORT_LIMIT = 20_000;
const reasonOf = (cause: unknown) => (cause instanceof ApiError ? cause.message : "Unexpected error.");

export function AuditLogPage() {
  const [params, setParams] = useSearchParams();
  const eventType = EVENT_TYPES.find((type) => type === params.get("event")) ?? null;
  const actor = params.get("actor") ?? "";
  const before = Number(params.get("before")) || null;
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const incidentLinks = can(useCurrentUser(), "incidents.read");

  useEffect(() => {
    const controller = new AbortController();
    getAuditPage({ eventType, actor, before }, controller.signal).then(
      (page) => setLoad({ kind: "ready", page }),
      (cause: unknown) => {
        if (!controller.signal.aborted) setLoad({ kind: "error", message: `Could not load the audit log. ${reasonOf(cause)}` });
      },
    );
    return () => controller.abort();
  }, [eventType, actor, before, attempt]);

  const setFilter = (name: "event" | "actor", value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    next.delete("before");
    setParams(next, { replace: true });
  };
  const goTo = (value: number | null) => {
    const next = new URLSearchParams(params);
    if (value === null) next.delete("before");
    else next.set("before", String(value));
    setParams(next);
  };

  return (
    <section>
      <PageHeader title={PAGE_LABELS.auditLog} actions={<ExportButton eventType={eventType} actor={actor} />}>Every recorded action, newest first. Records can be added but not changed or deleted by the application.</PageHeader>
      <div className="audit-checks">
        <Verification />
        <ReportCheck />
      </div>

      <div className="filters">
        <label>
          Event{" "}
          <select value={eventType ?? ""} onChange={(event) => setFilter("event", event.target.value)}>
            <option value="">All</option>
            {EVENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {AUDIT_EVENT_LABELS[type]}
              </option>
            ))}
          </select>
        </label>
        <form
          role="search"
          aria-label="Records of one actor"
          onSubmit={(event) => {
            event.preventDefault();
            setFilter("actor", String(new FormData(event.currentTarget).get("actor") ?? "").trim());
          }}
        >
          <label>
            Actor <input key={actor} name="actor" type="text" defaultValue={actor} autoComplete="off" />
          </label>{" "}
          <button type="submit">Show</button>
        </form>
      </div>

      {load.kind === "loading" && <PageState kind="loading" message="Loading the audit log…" />}
      {load.kind === "error" && (
        <PageState kind="error" message={load.message} onRetry={() => setAttempt((value) => value + 1)} />
      )}
      {load.kind === "ready" && load.page.items.length === 0 && <PageState kind="empty" message="No audit records match." />}
      {load.kind === "ready" && load.page.items.length > 0 && (
        <>
          <DataTable
            caption="Audit records"
            className="audit-table"
            rows={load.page.items}
            rowKey={(item) => String(item.seq)}
            columns={
              [
                { key: "seq", header: "No.", renderCell: ({ seq }) => seq },
                {
                  key: "time",
                  header: "Time",
                  renderCell: ({ record }) => (
                    <time dateTime={record.occurred_at} title={record.occurred_at}>
                      {formatLocalDateTime(record.occurred_at)}
                    </time>
                  ),
                },
                {
                  key: "event",
                  header: "Event",
                  renderCell: ({ record }) => (
                    <>
                      {AUDIT_EVENT_LABELS[record.event_type]}
                      {record.simulated && <span className="simulated-badge"> [SIMULATED]</span>}
                    </>
                  ),
                },
                {
                  key: "actor",
                  header: "Actor",
                  renderCell: ({ record }) => (
                    <>
                      {record.actor}
                      {record.actor_role && <span className="muted"> ({ROLE_LABELS[record.actor_role]})</span>}
                    </>
                  ),
                },
                { key: "result", header: "Result", renderCell: ({ record }) => AUDIT_RESULT_LABELS[record.result] },
                {
                  key: "incident",
                  header: "Incident",
                  renderCell: ({ record }) => {
                    if (!record.incident_id) return "-";
                    if (!incidentLinks) return <span className="mono">{record.incident_id}</span>;
                    return (
                      <Link className="mono" to={`/incidents/${encodeURIComponent(record.incident_id)}`}>
                        {record.incident_id}
                      </Link>
                    );
                  },
                },
                {
                  key: "details",
                  header: "Details",
                  renderCell: ({ record }) =>
                    detailPairs(record)
                      .map(([key, value]) => `${key}: ${value}`)
                      .join("; ") || "-",
                },
              ] satisfies DataTableColumn<Item>[]
            }
          />
          <nav className="pager" aria-label="Pages of the audit log">
            <button type="button" disabled={before === null} onClick={() => goTo(null)}>
              Newest
            </button>
            <button type="button" disabled={load.page.next_before === null} onClick={() => goTo(load.page.next_before)}>
              Older
            </button>
          </nav>
        </>
      )}
    </section>
  );
}

/** Every record of the current filter as CSV, for a spreadsheet. The proof stays the chain, not this file. */
function ExportButton({ eventType, actor }: { eventType: AuditEventType | null; actor: string }) {
  const { busy, notice, run } = useAction();
  const collect = async () => {
    const items: Item[] = [];
    let before: number | null = null;
    do {
      const page: AuditPage = await getAuditPage({ eventType, actor, before });
      items.push(...page.items);
      before = page.next_before;
    } while (before !== null && items.length < EXPORT_LIMIT);
    return { items, more: before !== null };
  };
  const save = ({ items }: { items: Item[] }) =>
    download(
      `icd-audit-${new Date().toISOString().slice(0, 10)}.csv`,
      csv([
        ["number", "time_utc", "event", "actor", "role", "result", "incident", "simulated", "details"],
        ...items.map(({ seq, record }) => [
          seq, record.occurred_at, record.event_type, record.actor, record.actor_role, record.result, record.incident_id, record.simulated,
          detailPairs(record).map(([key, value]) => `${key}: ${value}`).join("; "),
        ]),
      ]),
      "text/csv",
    );
  return (
    <>
      <NoticeLine notice={notice} />
      <button type="button" disabled={busy} onClick={() => void run(collect(), ({ items, more }) => (more ? `The newest ${items.length} records are in the file; there are more.` : `${counted(items.length, "record")} saved.`), save)}>
        {busy ? "Reading…" : "Download CSV"}
      </button>
    </>
  );
}

function Verification() {
  const [check, setCheck] = useState<Check>({ kind: "idle" });
  const run = () => {
    setCheck({ kind: "running" });
    verifyAudit().then(
      (result) => setCheck({ kind: "done", result }),
      (cause: unknown) => setCheck({ kind: "error", message: `Could not check the audit trail. ${reasonOf(cause)}` }),
    );
  };
  return (
    <section className="box" aria-labelledby="audit-check">
      <h2 id="audit-check">Has it been tampered with?</h2>
      <p>
        Each record is sealed with a fingerprint of the one before it, so a changed, removed or inserted record breaks the
        chain. Records cut off at the end only show when compared with a checkpoint kept outside ICD.
      </p>
      <button type="button" onClick={run} disabled={check.kind === "running"}>
        {check.kind === "running" ? "Checking every record…" : "Check now"}
      </button>
      {check.kind === "error" && (
        <p className="form-error" role="alert">
          {check.message}
        </p>
      )}
      {check.kind === "done" && check.result.intact && (
        <p role="status">
          <strong>Intact.</strong> {check.result.checked} records checked at {formatLocalDateTime(check.result.verified_at)}.
          {check.result.backfilled > 0 &&
            ` ${check.result.backfilled} older records were sealed later, when this protection was added; changes before that cannot be seen.`}{" "}
          Last fingerprint: <code>{check.result.head_hash.slice(0, 16)}</code>
        </p>
      )}
      {check.kind === "done" && !check.result.intact && (
        <div className="form-error" role="alert">
          <p>
            <strong>Not intact.</strong> The audit trail was changed outside the application. Keep the database as it is and
            compare it with a backup.
          </p>
          <ul>
            {check.result.problems.slice(0, 20).map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

type FileCheck = { kind: "idle" | "running" } | { kind: "error"; message: string } | { kind: "done"; name: string; result: ExportCheck };

/** The file never leaves the browser: only its fingerprint is compared with the audit trail. */
function ReportCheck() {
  const [check, setCheck] = useState<FileCheck>({ kind: "idle" });
  const run = (file: File) => {
    setCheck({ kind: "running" });
    sha256OfFile(file)
      .then(checkExport)
      .then(
        (result) => setCheck({ kind: "done", name: file.name, result }),
        (cause: unknown) => setCheck({ kind: "error", message: `Could not check the file. ${reasonOf(cause)}` }),
      );
  };
  const record = check.kind === "done" ? check.result.record : null;
  return (
    <section className="box" aria-labelledby="report-check">
      <h2 id="report-check">Is this incident report genuine?</h2>
      <p>Choose a report file that somebody gave you. ICD tells you whether it created exactly this file.</p>
      <label className="field">
        Report file (JSON)
        <input
          type="file"
          accept=".json"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) run(file);
          }}
        />
      </label>
      {check.kind === "running" && <p role="status">Checking…</p>}
      {check.kind === "error" && (
        <p className="form-error" role="alert">
          {check.message}
        </p>
      )}
      {check.kind === "done" &&
        (record ? (
          <p role="status">
            <strong>Genuine.</strong> {record.actor} exported {check.name} for incident {record.incident_id} on{" "}
            {formatLocalDateTime(record.occurred_at)}, and it was not changed since.
          </p>
        ) : (
          <p className="form-error" role="alert">
            <strong>Not known.</strong> ICD never created this file, or somebody changed it afterwards.
          </p>
        ))}
    </section>
  );
}
