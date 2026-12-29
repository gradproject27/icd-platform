import { useEffect, useState } from "react";
import { Link } from "react-router";
import { ApiError } from "../api/errors";
import { listIncidents } from "../api/incidents";
import type { IncidentSummary } from "../api/proposed";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { Chips, PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { RiskChip, SeverityChip } from "../components/RiskChip";
import { StatusChip } from "../components/StatusChip";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { STUB_BANNER } from "../incidents/format";
import { reviewGroups, type ReviewGroup } from "../incidents/review";
import { PAGE_LABELS, SCENARIO_LABELS, SIMULATED_LABEL } from "../labels";
import { RecentDecisions } from "../incidents/ScenarioMeta";

// Review queue (S8-D10; response-workflow-spec.md section 5 and T04, T12, T16). Incidents that
// wait for an analyst with no timer: nothing runs on its own for them. The incidents and their
// risk, confidence and recommendation come from the API; incidents/review.ts groups them.

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; items: IncidentSummary[]; total: number; stub: boolean };

/** Oldest first, so what is left out waits for the next visit instead of for ever. */
const MAX_SHOWN = 500;

const confidenceText = (confidence: number | null | undefined) =>
  confidence === null || confidence === undefined ? "Not available" : `${Math.round(confidence * 100)}%`;

export function ReviewQueuePage() {
  const current = useCurrentUser();
  const [load, setLoad] = useState<LoadState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    listIncidents(
      { status: ["awaiting_human_decision", "escalated"], sort: "first_event_at", limit: MAX_SHOWN },
      controller.signal,
    ).then(
      ({ data, stub }) => setLoad({ kind: "ready", items: data.items, total: data.total, stub }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const reason = error instanceof ApiError ? error.message : "Unexpected error.";
        setLoad({ kind: "error", message: `Could not load the review queue. ${reason}` });
      },
    );
    return () => controller.abort();
  }, [attempt]);

  const filters = useUrlFilters();
  const whose = oneOf(filters.get("owner"), ["mine", "nobody"] as const) ?? "";
  const all = load.kind === "ready" ? load.items : [];
  const mine = all.filter((item) => current.kind === "known" && item.assignee === current.user);
  const unowned = all.filter((item) => !item.assignee);
  const canDecide = can(current, "incidents.decide");

  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.review}
        actions={<Chips label="Whose" value={whose} options={[["", "All", all.length], ["mine", "Mine", mine.length], ["nobody", "Nobody's", unowned.length]]} onChange={(value) => filters.set("owner", value)} />}
      >
        Incidents that wait for a person with no running response window. Oldest first.
      </PageHeader>

      {load.kind === "ready" && load.stub && (
        <p className="stub-banner" role="note">
          {STUB_BANNER}
        </p>
      )}
      {current.kind === "known" && !canDecide && (
        <p className="note" role="note">
          Read-only: only a Security Analyst can decide.
        </p>
      )}

      {load.kind === "loading" && <PageState kind="loading" message="Loading the review queue…" />}
      {load.kind === "error" && (
        <PageState
          kind="error"
          message={load.message}
          onRetry={() => {
            setLoad({ kind: "loading" });
            setAttempt((value) => value + 1);
          }}
        />
      )}
      {load.kind === "ready" && (
        <>
          {load.total > load.items.length && (
            <p className="note" role="note">
              Showing the {load.items.length} oldest of {load.total} waiting incidents.
            </p>
          )}
          <Queue items={whose === "mine" ? mine : whose === "nobody" ? unowned : all} />
        </>
      )}
      <RecentDecisions />
    </section>
  );
}

function Queue({ items }: { items: IncidentSummary[] }) {
  const { groups, escalated, other } = reviewGroups(items);
  const waiting = groups.reduce((sum, group) => sum + group.items.length, 0);

  return (
    <>
      {waiting === 0 && escalated.length === 0 && (
        <PageState kind="empty" message="Nothing waits for review." />
      )}
      {groups.map((group) => (
        <QueueGroup key={group.id} group={group} />
      ))}
      <QueueGroup
        group={{
          id: "escalated",
          title: "Escalated",
          note: "ICD did not act: the analysis failed, no scenario fits, the asset is critical, protected or unknown, or a simulated action failed. A Security Analyst selects a scenario or marks it no response needed.",
          items: escalated,
        }}
      />
      {other > 0 && (
        <p className="muted">
          {other} more {other === 1 ? "incident awaits" : "incidents await"} a decision with a High risk at confidence 0.75 or
          more, or with no score. <Link to="/incidents?state=awaiting_human_decision">Open them in the incident list</Link>.
        </p>
      )}
    </>
  );
}

function QueueGroup({ group }: { group: ReviewGroup }) {
  const headingId = `review-${group.id}`;
  return (
    <section className="box" aria-labelledby={headingId}>
      <h2 id={headingId}>
        {group.title} ({group.items.length})
      </h2>
      <p className="muted">{group.note}</p>
      {group.items.length === 0 ? (
        <p>None.</p>
      ) : (
        <DataTable
          caption={`${group.title} incidents`}
          columns={[
            {
              key: "id",
              header: "Incident ID",
              renderCell: ({ incident }) => (
                <Link className="mono" to={`/incidents/${encodeURIComponent(incident.incident_id)}`}>
                  {incident.incident_id}
                </Link>
              ),
            },
            { key: "time", header: "First event", renderCell: ({ incident }) => <RelativeAbsoluteTime iso={incident.first_event_at} /> },
            { key: "severity", header: "Severity", renderCell: ({ incident }) => <SeverityChip risk={incident.risk} /> },
            { key: "type", header: "Type", renderCell: ({ incident }) => incident.incident_type ?? "Not classified" },
            { key: "risk", header: "Risk", renderCell: ({ incident }) => <RiskChip risk={incident.risk} /> },
            {
              key: "state",
              header: "State",
              renderCell: ({ incident }) => <StatusChip status={incident.status ?? "new"} />,
            },
            { key: "owner", header: "Owner", renderCell: ({ assignee }) => assignee ?? <span className="muted">Nobody</span> },
            { key: "confidence", header: "Confidence", renderCell: ({ incident }) => confidenceText(incident.confidence) },
            {
              key: "recommended",
              header: "Recommended (advice)",
              renderCell: ({ recommended_scenario_id: recommended }) => (
                <span title={recommended ? SCENARIO_LABELS[recommended] : undefined}>
                  {recommended ? <span className="mono">{recommended} (SIMULATED)</span> : "No matching scenario"}
                </span>
              ),
            },
            {
              key: "review",
              header: "Review",
              renderCell: ({ incident }) => {
                const simulatedId = `review-simulated-${encodeURIComponent(incident.incident_id)}`;
                return (
                  <Link
                    className="mono"
                    to={`/incidents/${encodeURIComponent(incident.incident_id)}/decision`}
                    aria-label={`Review ${incident.incident_id}`}
                    aria-describedby={simulatedId}
                  >
                    Review <span id={simulatedId} className="simulated-badge">{SIMULATED_LABEL}</span>
                  </Link>
                );
              },
            },
          ] satisfies DataTableColumn<IncidentSummary>[]}
          rows={group.items}
          rowKey={({ incident }) => incident.incident_id}
        />
      )}
    </section>
  );
}
