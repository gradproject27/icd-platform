import { Link } from "react-router";
import type { ResponseAction } from "../api/contracts";
import { listIncidents } from "../api/incidents";
import type { SimulatedContainment } from "../api/proposed";
import { getResponseRules } from "../api/grc";
import { listActions, listBlocks } from "../api/soc";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SelectFilter } from "../components/Filters";
import { Badge, Card, Loaded, PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { ACTION_STATE_LABELS, ACTION_TRIGGER_LABELS, SCENARIO_LABELS, PAGE_LABELS } from "../labels";
import { LEVEL_LABELS } from "./impact";

// What was done, by whose decision, and what is still in force. Every action is a simulation.

const PAGE_SIZE = 50;
type State = keyof typeof ACTION_STATE_LABELS;
const STATES = Object.keys(ACTION_STATE_LABELS) as State[];

const targetText = ({ host, ip, account }: ResponseAction["target"]) =>
  [host && `host ${host}`, ip && `address ${ip}`, account && `account ${account}`].filter(Boolean).join(", ") || "-";

export function ResponseCenterPage() {
  const filters = useUrlFilters();
  const state = oneOf(filters.get("state"), STATES);
  const actions = useLoad(
    (signal) => listActions({ state, limit: PAGE_SIZE, offset: filters.offset }, signal),
    "the response actions",
    `${state}|${filters.offset}`,
  );
  const blocks = useLoad((signal) => listBlocks("active", signal), "the blocks in force");
  const waiting = useLoad(
    (signal) => listIncidents({ status: ["awaiting_human_decision", "escalated"], limit: 1 }, signal),
    "the waiting decisions",
  );

  return (
    <section>
      <PageHeader title={PAGE_LABELS.responses}>
        Every response so far, who approved it and what came of it. ICD records what an action would do and changes no real
        system.
      </PageHeader>
      {waiting.load.kind === "error" && <PageState kind="error" message={waiting.load.message} onRetry={waiting.reload} />}
      {waiting.load.kind === "ready" && (
        <p className={waiting.load.data.data.total > 0 ? "box box--warn" : "note"} role="status">
          {waiting.load.data.data.total === 0 ? (
            "No incident waits for a decision."
          ) : (
            <>
              {waiting.load.data.data.total} {waiting.load.data.data.total === 1 ? "incident waits" : "incidents wait"} for a
              person to decide. <Link to="/review">Open the Investigation Queue</Link>
            </>
          )}
        </p>
      )}

      <section aria-labelledby="actions-heading">
        <h2 id="actions-heading">Actions</h2>
        <div className="filters">
          <SelectFilter
            label="Outcome"
            value={state ?? ""}
            options={STATES.map((value) => [value, ACTION_STATE_LABELS[value]] as const)}
            onChange={(value) => filters.set("state", value)}
          />
        </div>
        {actions.load.kind === "loading" && <PageState kind="loading" message="Loading the actions…" />}
        {actions.load.kind === "error" && <PageState kind="error" message={actions.load.message} onRetry={actions.reload} />}
        {actions.load.kind === "ready" && actions.load.data.items.length === 0 && (
          <PageState kind="empty" message={state ? "No action has this outcome." : "No response was approved yet."} />
        )}
        {actions.load.kind === "ready" && actions.load.data.items.length > 0 && (
          <>
            <DataTable
              caption="Response actions, newest first"
              rows={actions.load.data.items}
              rowKey={(action) => action.action_id}
              columns={
                [
                  {
                    key: "time",
                    header: "Time",
                    renderCell: (action) => (
                      <RelativeAbsoluteTime iso={action.executed_at ?? action.decided_at ?? action.proposed_at} />
                    ),
                  },
                  {
                    key: "action",
                    header: "Action",
                    rowHeader: true,
                    renderCell: (action) => (
                      <>
                        {SCENARIO_LABELS[action.scenario_id]}
                        <div className="cell-note">{targetText(action.target)}</div>
                      </>
                    ),
                  },
                  {
                    key: "outcome",
                    header: "Outcome",
                    renderCell: (action) => (
                      <>
                        {ACTION_STATE_LABELS[action.state as State]}
                        {action.failure_reason && <div className="cell-note">{action.failure_reason}</div>}
                      </>
                    ),
                  },
                  {
                    key: "by",
                    header: "Decided by",
                    renderCell: (action) => (
                      <>
                        {action.decided_by ?? "system"}
                        <div className="cell-note">
                          {(action.trigger && ACTION_TRIGGER_LABELS[action.trigger]) ?? action.trigger}
                          {action.comment && `: ${action.comment}`}
                        </div>
                      </>
                    ),
                  },
                  {
                    key: "incident",
                    header: "Incident",
                    renderCell: (action) => (
                      <Link className="mono" to={`/incidents/${encodeURIComponent(action.incident_id)}`}>
                        {action.incident_id}
                      </Link>
                    ),
                  },
                ] satisfies DataTableColumn<ResponseAction>[]
              }
            />
            <Pager
              total={actions.load.data.total}
              limit={PAGE_SIZE}
              offset={filters.offset}
              what="actions"
              onOffset={(value) => filters.set("offset", value ? String(value) : null)}
            />
          </>
        )}
      </section>

      <RuleCard />

      <section aria-labelledby="blocks-heading">
        <h2 id="blocks-heading">Simulated address blocks in force</h2>
        {blocks.load.kind === "loading" && <PageState kind="loading" message="Loading the blocks…" />}
        {blocks.load.kind === "error" && <PageState kind="error" message={blocks.load.message} onRetry={blocks.reload} />}
        {blocks.load.kind === "ready" && blocks.load.data.items.length === 0 && (
          <PageState kind="empty" message="No simulated block is in force." />
        )}
        {blocks.load.kind === "ready" && blocks.load.data.items.length > 0 && (
          <DataTable
            caption="Simulated address blocks in force"
            rows={blocks.load.data.items}
            rowKey={(block) => block.containment_id}
            columns={
              [
                {
                  key: "ip",
                  header: "Address",
                  rowHeader: true,
                  renderCell: (block) => (
                    <>
                      <span className="mono">{block.target}</span>
                    </>
                  ),
                },
                { key: "since", header: "Since", renderCell: (block) => formatLocalDateTime(block.started_at) },
                { key: "until", header: "Ends by itself", renderCell: (block) => formatLocalDateTime(block.ends_at) },
                {
                  key: "incident",
                  header: "Incident",
                  renderCell: (block) => (
                    <Link className="mono" to={`/incidents/${encodeURIComponent(block.incident_id)}`}>
                      {block.incident_id}
                    </Link>
                  ),
                },
              ] satisfies DataTableColumn<SimulatedContainment>[]
            }
          />
        )}
      </section>
    </section>
  );
}

/** Both rules side by side on the stored incidents, for the person who chooses between them. */
function RuleCard() {
  const { load, reload } = useLoad(getResponseRules, "the rules for a response window");
  return (
    <Card title="What opens a response window" note="A person can decide at any time. A window calls one at once, and only inside it ICD may act alone (simulated)">
      <Loaded load={load} reload={reload} what="the rules for a response window">
        {(rules) => {
          const attack = rules.active === "attack";
          const limit = `${Math.round(rules.confidence_threshold * 100)}%`;
          return (
            <>
              <ul className="pairs">
                <li>
                  <span>High risk, and evidence confidence of {limit} or more<span className="cell-note">Would open a window for {rules.opened_by_risk} of {rules.analysed} analysed incidents</span></span>
                  <Badge tone="ok">On</Badge>
                </li>
                <li>
                  <span>Also a clear attack: certainty and harm both High or above on the target, with the same confidence<span className="cell-note">Would open a window for {rules.opened_by_attack} of {rules.analysed} analysed incidents</span></span>
                  <Badge tone={attack ? "ok" : "quiet"}>{attack ? "On" : "Off"}</Badge>
                </li>
              </ul>
              {!attack && <p className="card__note">The second rule waits for the decision of your supervisor. The administrator switches it on with ICD_RESPONSE_RULE=attack.</p>}
              {rules.only_by_attack.length > 0 && (
                <DataTable
                  caption="Incidents that only the second rule covers"
                  captionClassName=""
                  rows={rules.only_by_attack}
                  rowKey={(row) => row.incident_id}
                  columns={[
                    { key: "incident", header: "Incident", rowHeader: true, renderCell: (row) => <><Link className="mono" to={`/incidents/${encodeURIComponent(row.incident_id)}`}>{row.incident_id}</Link><span className="cell-note">{row.incident_type ?? "Not classified"}</span></> },
                    { key: "target", header: "Target", renderCell: (row) => <>{row.asset_id ?? row.host}{row.tier !== null && <span className="cell-note">Tier {row.tier}</span>}</> },
                    { key: "why", header: "Certainty, harm", renderCell: (row) => `${LEVEL_LABELS[row.certainty]}, ${LEVEL_LABELS[row.harm]}` },
                    { key: "risk", header: "Risk", renderCell: (row) => LEVEL_LABELS[row.risk] },
                    { key: "alone", header: "In the window", renderCell: (row) => (row.automatic_allowed ? "ICD may act alone (simulated)" : "A person decides") },
                  ]}
                />
              )}
            </>
          );
        }}
      </Loaded>
    </Card>
  );
}
