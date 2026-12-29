import { Link } from "react-router";
import type { SlaLevel, SlaReport } from "../api/c1";
import { getSla, setSlaTarget } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { DataTable } from "../components/DataTable";
import { minutesText } from "../components/duration";
import { Badge, Card, Empty, Loaded, NoticeLine, PageHeader } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS, RISK_LEVEL_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

export function SlaPage() {
  const { hours, label } = useTimeWindow();
  const { load, reload } = useLoad((signal) => getSla({ hours }, signal), "the targets", String(hours));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.sla}>
        Every scored incident has two clocks: until somebody takes it, and until a person decides. {label}.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the targets">
        {(report) => <Report report={report} onChanged={reload} />}
      </Loaded>
    </section>
  );
}

function Report({ report, onChanged }: { report: SlaReport; onChanged: () => void }) {
  return (
    <>
      <div className="card-grid card-grid--three">
        {report.levels.map((level) => (
          <Level key={`${level.target.level}|${level.target.changed_at}`} level={level} onChanged={onChanged} />
        ))}
      </div>
      <Card title="Undecided, most urgent first">
        {report.open.length === 0 ? (
          <Empty title="No scored incident waits" />
        ) : (
          <DataTable
            caption="Undecided incidents by deadline"
            rows={report.open}
            rowKey={(item) => item.incident_id}
            columns={[
              {
                key: "incident",
                header: "Incident",
                rowHeader: true,
                renderCell: (item) => (
                  <>
                    <Link className="mono" to={`/incidents/${encodeURIComponent(item.incident_id)}`}>{item.incident_id}</Link>
                    <span className="cell-note">{item.incident_type ?? "Not classified"}</span>
                  </>
                ),
              },
              { key: "level", header: "Risk", renderCell: (item) => RISK_LEVEL_LABELS[item.level] },
              { key: "waits", header: "Waits for", renderCell: (item) => (item.waits_for === "take" ? "An owner" : "A decision") },
              { key: "due", header: "Due", renderCell: (item) => <RelativeAbsoluteTime iso={item.due_at} /> },
              { key: "state", header: "State", renderCell: (item) => <Badge tone={item.overdue ? "bad" : "ok"}>{item.overdue ? "Overdue" : "In time"}</Badge> },
              { key: "owner", header: "Owner", renderCell: (item) => item.assignee ?? <span className="muted">Nobody</span> },
            ]}
          />
        )}
        {report.unscored > 0 && <p className="card__note">No target applies to {counted(report.unscored, "incident")} without a risk level.</p>}
      </Card>
    </>
  );
}

function Level({ level, onChanged }: { level: SlaLevel; onChanged: () => void }) {
  const mayEdit = can(useCurrentUser(), "soc.manage");
  const { busy, notice, run } = useAction();
  const { target } = level;
  const name = RISK_LEVEL_LABELS[target.level];
  const late = level.decided_late + level.overdue;
  return (
    <Card
      title={`${name} risk`}
      note={`Take within ${minutesText(target.take_minutes)}, decide within ${minutesText(target.decide_minutes)}`}
      action={<Badge tone={late > 0 ? "bad" : level.incidents ? "ok" : "quiet"}>{level.incidents ? (late > 0 ? `${late} late` : "In time") : "No incidents"}</Badge>}
    >
      <dl className="facts">
        <dt>Incidents</dt>
        <dd>{level.incidents}</dd>
        <dt>Taken in time / late</dt>
        <dd>{level.taken_in_time} / {level.taken_late}</dd>
        <dt>Decided in time / late</dt>
        <dd>{level.decided_in_time} / {level.decided_late}</dd>
        <dt>Waiting, still in time</dt>
        <dd>{level.waiting}</dd>
        <dt>Waiting, overdue</dt>
        <dd>{level.overdue}</dd>
      </dl>
      <p className="card__note">{target.changed_by ? `Target set by ${target.changed_by}.` : "ICD's default target."}</p>
      {mayEdit && (
        <details>
          <summary>Change the target</summary>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(
                setSlaTarget({ level: target.level, take_minutes: Number(text("take")), decide_minutes: Number(text("decide")) }),
                "Target changed.",
                onChanged,
              );
            }}
          >
            <label className="field">
              Take within (minutes)
              <input name="take" type="number" min={1} max={129600} defaultValue={target.take_minutes} required />
            </label>
            <label className="field">
              Decide within (minutes)
              <input name="decide" type="number" min={1} max={129600} defaultValue={target.decide_minutes} required />
            </label>
            <button type="submit" disabled={busy}>Save</button>
          </form>
        </details>
      )}
      <NoticeLine notice={notice} />
    </Card>
  );
}
