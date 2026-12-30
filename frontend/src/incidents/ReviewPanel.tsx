import { useState } from "react";
import type { IncidentReview } from "../api/c1";
import type { IncidentStatus } from "../api/contracts";
import { approveReview, getReview, writeReview } from "../api/grc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable } from "../components/DataTable";
import { durationText, minutesText } from "../components/duration";
import { Badge, Card, Loaded, NoticeLine } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { dayFromToday } from "./register";

const STEPS: Record<IncidentReview["checks"][number]["step"], [string, string]> = {
  detect: ["Detect", "MTTD"],
  contain: ["Contain (simulated)", "MTTC"],
  recover: ["End of the case", "MTTR"],
};

type Action = NonNullable<IncidentReview["written"]>["actions"][number];

/** What to learn from an incident: ICD drafts it from its records, people write and approve it. */
export function ReviewPanel({ incidentId, status }: { incidentId: string; status: IncidentStatus }) {
  const user = useCurrentUser();
  const { load, reload, setData } = useLoad((signal) => getReview(incidentId, signal), "the review", `${incidentId}|${status}`);
  const { busy, notice, run } = useAction();
  const [editing, setEditing] = useState(false);
  const mayWrite = can(user, "cases.work");
  const mayApprove = can(user, "soc.manage");
  const me = user.kind === "known" ? user.user : null;
  return (
    <Loaded load={load} reload={reload} what="the review">
      {(review) => {
        const { written } = review;
        return (
          <>
            <NoticeLine notice={notice} />
            <div className="workspace__grid">
              <div className="workspace__main">
                <Card title="What happened" note={review.what}>
                  <DataTable
                    caption="Times of this incident"
                    rows={review.checks}
                    rowKey={(check) => check.step}
                    columns={[
                      { key: "step", header: "Step", rowHeader: true, renderCell: ({ step }) => <>{STEPS[step][0]} <span className="muted">{STEPS[step][1]}</span></> },
                      { key: "took", header: "Took", renderCell: ({ seconds }) => (seconds === null ? <span className="muted">Not yet</span> : durationText(seconds)) },
                      { key: "target", header: "Target", renderCell: ({ target_minutes }) => (target_minutes === null ? "-" : minutesText(target_minutes)) },
                      { key: "met", header: "Result", renderCell: ({ met }) => (met === null ? "-" : <Badge tone={met ? "ok" : "bad"}>{met ? "In time" : "Late"}</Badge>) },
                    ]}
                  />
                  <p className="card__note">Detect counts from the first log line to the moment ICD had the incident, so an old log file gives a long time. {review.recovery_limit}</p>
                </Card>
                <Card title="Draft by ICD" note="Found by fixed rules in the records of this incident, not by the AI">
                  <ul className="pairs">
                    {review.findings.map((item) => (
                      <li key={item.text}>
                        <span>{item.text}{item.proposal && <span className="cell-note">Proposal: {item.proposal}</span>}</span>
                        <Badge tone={item.kind === "good" ? "ok" : "warn"}>{item.kind === "good" ? "Went well" : "Improve"}</Badge>
                      </li>
                    ))}
                  </ul>
                </Card>
                <Card
                  title="Review by the team"
                  action={written && <Badge tone={written.approved_by ? "ok" : "warn"}>{written.approved_by ? "Approved" : "Not approved yet"}</Badge>}
                >
                  {review.changed_since_approval && <p className="note" role="note">The records changed after the approval. Read the draft again.</p>}
                  {written && !editing ? (
                    <>
                      <dl className="stacked-list">
                        <dt>Root cause</dt>
                        <dd>{written.root_cause}</dd>
                        <dt>Lessons</dt>
                        <dd>{written.lessons}</dd>
                        <dt>Actions</dt>
                        <dd>{written.actions.length ? <ul>{written.actions.map((one) => <li key={one.text}>{one.text} ({one.owner}, until {one.due})</li>)}</ul> : "None"}</dd>
                        {written.exercise_run_id && <><dt>Exercise</dt><dd className="mono">{written.exercise_run_id}</dd></>}
                      </dl>
                      <p className="card__note">
                        Version {written.version} by {written.written_by}, {formatLocalDateTime(written.written_at)}.{written.approved_by && ` Approved by ${written.approved_by}.`}
                      </p>
                      {mayWrite && <button type="button" onClick={() => setEditing(true)}>Change it</button>}{" "}
                      {mayApprove && !written.approved_by && (
                        written.written_by === me ? <span className="cell-note">You wrote it, so another manager must approve it.</span>
                        : review.finished ? <button type="button" className="button--primary" disabled={busy} onClick={() => void run(approveReview(incidentId, written.version), "Approved.", setData)}>Approve</button>
                        : <span className="cell-note">It can be approved after the incident has ended.</span>
                      )}
                    </>
                  ) : mayWrite ? (
                    <ReviewForm
                      review={review}
                      busy={busy}
                      onSave={(body) => void run(writeReview(incidentId, body), "Saved. Another person can approve it now.", (saved) => { setData(saved); setEditing(false); })}
                    />
                  ) : (
                    <p className="muted">Nobody has written it yet.</p>
                  )}
                </Card>
              </div>
              <div className="workspace__aside">
                <Card title="Timeline">
                  <ol className="pairs">
                    {review.timeline.map((entry, index) => (
                      <li key={index}><span>{entry.text}{entry.who && <span className="cell-note">{entry.who}</span>}</span><span className="muted">{formatLocalDateTime(entry.at)}</span></li>
                    ))}
                  </ol>
                </Card>
              </div>
            </div>
          </>
        );
      }}
    </Loaded>
  );
}

function ReviewForm({ review, busy, onSave }: { review: IncidentReview; busy: boolean; onSave: (body: Parameters<typeof writeReview>[1]) => void }) {
  const { written } = review;
  const proposals = review.findings.flatMap((item) => (item.proposal ? [item.proposal] : []));
  const [actions, setActions] = useState<Action[]>(written?.actions ?? []);
  const change = (index: number, part: Partial<Action>) => setActions(actions.map((one, at) => (at === index ? { ...one, ...part } : one)));
  const add = (text: string) => setActions([...actions, { text, owner: "", due: dayFromToday(30) }]);
  const open = proposals.filter((text) => !actions.some((one) => one.text === text));
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        const text = formText(event.currentTarget);
        onSave({ root_cause: text("cause"), lessons: text("lessons"), exercise_run_id: text("exercise") || null, actions, version: written?.version ?? 0 });
      }}
    >
      <label className="field">Root cause: why could it happen?<textarea name="cause" rows={3} maxLength={2000} defaultValue={written?.root_cause} required /></label>
      <label className="field">Lessons<textarea name="lessons" rows={3} maxLength={2000} defaultValue={written?.lessons} required /></label>
      <label className="field">Number of the exercise (only when this was a test)<input name="exercise" maxLength={128} defaultValue={written?.exercise_run_id ?? ""} /></label>
      {actions.map((one, index) => (
        <div key={index} className="inline-form">
          <input aria-label={`Action ${index + 1}`} value={one.text} maxLength={300} required onChange={(event) => change(index, { text: event.target.value })} />
          <input aria-label={`Owner of action ${index + 1}`} placeholder="Owner" value={one.owner} maxLength={120} required onChange={(event) => change(index, { owner: event.target.value })} />
          <input aria-label={`Day of action ${index + 1}`} type="date" value={one.due} required onChange={(event) => change(index, { due: event.target.value })} />
          <button type="button" className="button--quiet" onClick={() => setActions(actions.filter((_, at) => at !== index))}>Remove</button>
        </div>
      ))}
      <p>
        <button type="button" onClick={() => add("")}>Add an action</button>{" "}
        {open.length > 0 && <button type="button" onClick={() => setActions([...actions, ...open.slice(0, 30 - actions.length).map((text) => ({ text, owner: "", due: dayFromToday(30) }))])}>Take over ICD&apos;s proposals</button>}
      </p>
      <button type="submit" className="button--primary" disabled={busy}>Save the review</button>
    </form>
  );
}
