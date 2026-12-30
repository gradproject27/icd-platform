import { useState } from "react";
import { Link } from "react-router";
import type { CaseTask, CaseWork, Playbook } from "../api/c1";
import type { IncidentStatus } from "../api/contracts";
import { addDeadline, addTask, changeTask, getWork, listPlaybooks, meetDeadline, startPlaybook } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { Badge, Card, Loaded, Meter, NoticeLine } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, localInput, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { BreachCard } from "./BreachCard";

/** Deadlines that laws and contracts often set, as a start. The person decides which one applies. */
const DEADLINES = [["Report to the data protection authority", 72], ["First report to the customer", 24], ["Final report", 720]] as const;

/** Tasks, playbooks and deadlines of one incident. A task records what a person did; it runs nothing. */
export function WorkPanel({ incidentId, status }: { incidentId: string; status: IncidentStatus }) {
  const mayWork = can(useCurrentUser(), "cases.work") && status !== "closed";
  const { load, reload, setData } = useLoad((signal) => getWork(incidentId, signal), "the tasks", incidentId);
  const offered = useLoad((signal) => (mayWork ? listPlaybooks(signal, incidentId) : Promise.resolve({ items: [] as Playbook[] })), "the playbooks", `${incidentId}|${mayWork}`);
  const { busy, notice, run } = useAction();
  const save = (action: Promise<CaseWork>, text: string, done?: () => void) =>
    void run(action, text, (work) => {
      setData(work);
      done?.();
    });
  return (
    <Loaded load={load} reload={reload} what="the tasks">
      {({ tasks, runs, deadlines }) => {
        const finished = tasks.filter((task) => task.state !== "open").length;
        const started = new Set(runs.map((item) => item.playbook_id));
        const playbooks = offered.load.kind === "ready" ? offered.load.data.items.filter((item) => !started.has(item.playbook_id)) : [];
        return (
          <>
            <NoticeLine notice={notice} />
            <div className="workspace__grid">
              <div className="workspace__main">
                <Card title="Tasks" note={tasks.length ? undefined : "Start a playbook, or add single tasks"}>
                  {tasks.length > 0 && <Meter label="Done or skipped" part={finished} whole={tasks.length} tone="ok" />}
                  {runs.map((item) => (
                    <section key={item.run_id} className="task-group">
                      <h3>{item.name} <small className="muted">version {item.playbook_version}, started by {item.started_by}, {formatLocalDateTime(item.started_at)}</small></h3>
                      <Tasks tasks={tasks.filter((task) => task.run_id === item.run_id)} mayWork={mayWork} busy={busy} onChange={(task, state, note) => save(changeTask(incidentId, task.task_id, state, note), "Saved.")} />
                    </section>
                  ))}
                  <section className="task-group">
                    {runs.length > 0 && <h3>Other tasks</h3>}
                    <Tasks tasks={tasks.filter((task) => task.run_id === null)} mayWork={mayWork} busy={busy} onChange={(task, state, note) => save(changeTask(incidentId, task.task_id, state, note), "Saved.")} />
                  </section>
                  {mayWork && (
                    <form
                      className="inline-form"
                      onSubmit={(event) => {
                        event.preventDefault();
                        const form = event.currentTarget;
                        save(addTask(incidentId, formText(form)("title")), "Task added.", () => form.reset());
                      }}
                    >
                      <input name="title" aria-label="New task" placeholder="Add a task" maxLength={300} required />
                      <button type="submit" disabled={busy}>Add</button>
                    </form>
                  )}
                  <p className="card__note">A response is approved only on the decision page. Ticking a task changes no system.</p>
                </Card>
                <BreachCard incidentId={incidentId} version={JSON.stringify(deadlines)} onChanged={reload} />
              </div>
              <div className="workspace__aside">
                {mayWork && (
                  <Card title="Playbooks that fit" action={<Link to="/playbooks">All</Link>}>
                    {playbooks.length === 0 ? (
                      <p className="muted">{started.size ? "Every fitting playbook is started." : "No playbook fits this incident."}</p>
                    ) : (
                      <ul className="pairs">
                        {playbooks.map((item) => (
                          <li key={item.playbook_id}>
                            <span>{item.name}<span className="cell-note">{counted(item.steps.length, "step")}</span></span>
                            <button type="button" disabled={busy} aria-label={`Start ${item.name}`} onClick={() => save(startPlaybook(incidentId, item.playbook_id), `${item.name} started: its steps are tasks now.`)}>Start</button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </Card>
                )}
                <Card title="Deadlines" note="For reports that a law or a contract asks for">
                  {deadlines.length === 0 && <p className="muted">No deadline runs.</p>}
                  <ul className="pairs">
                    {deadlines.map((item) => {
                      const late = Date.parse(item.met_at ?? new Date().toISOString()) > Date.parse(item.due_at);
                      return (
                        <li key={item.deadline_id}>
                          <span>
                            {item.name}
                            <span className="cell-note">Due <RelativeAbsoluteTime iso={item.due_at} /></span>
                          </span>
                          {item.met_at ? (
                            <Badge tone={late ? "warn" : "ok"}>{late ? "Met late" : "Met"} by {item.met_by}</Badge>
                          ) : (
                            <span>
                              <Badge tone={late ? "bad" : "accent"}>{late ? "Overdue" : "Running"}</Badge>{" "}
                              {mayWork && <button type="button" disabled={busy} aria-label={`${item.name} is met`} onClick={() => save(meetDeadline(incidentId, item.deadline_id), "Recorded.")}>Met</button>}
                            </span>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                  {mayWork && <DeadlineForm busy={busy} onAdd={(body) => save(addDeadline(incidentId, body), `${body.name} runs.`)} />}
                </Card>
              </div>
            </div>
          </>
        );
      }}
    </Loaded>
  );
}

function Tasks({ tasks, mayWork, busy, onChange }: {
  tasks: CaseTask[];
  mayWork: boolean;
  busy: boolean;
  onChange: (task: CaseTask, state: CaseTask["state"], note: string | null) => void;
}) {
  const [skipping, setSkipping] = useState<number | null>(null);
  return (
    <ul className="tasks">
      {tasks.map((task) => (
        <li key={task.task_id} className={`tasks__item tasks__item--${task.state}`}>
          <label>
            <input type="checkbox" checked={task.state === "done"} disabled={!mayWork || busy} onChange={(event) => onChange(task, event.target.checked ? "done" : "open", null)} />
            <span>
              {task.title}
              {task.kind === "decision" && <> <Badge tone="warn">Decision by a person</Badge></>}
              {task.state !== "open" && task.finished_at && (
                <span className="cell-note">{task.state === "done" ? "Done" : "Skipped"} by {task.finished_by}, {formatLocalDateTime(task.finished_at)}{task.note && `: ${task.note}`}</span>
              )}
            </span>
          </label>
          {mayWork && task.state === "open" && skipping !== task.task_id && <button type="button" className="button--quiet" aria-label={`Skip ${task.title}`} onClick={() => setSkipping(task.task_id)}>Skip</button>}
          {mayWork && task.state === "skipped" && <button type="button" className="button--quiet" aria-label={`Open ${task.title} again`} disabled={busy} onClick={() => onChange(task, "open", null)}>Open again</button>}
          {skipping === task.task_id && (
            <form
              className="inline-form"
              onSubmit={(event) => {
                event.preventDefault();
                onChange(task, "skipped", formText(event.currentTarget)("note"));
                setSkipping(null);
              }}
            >
              <input name="note" aria-label="Why it is skipped" placeholder="Why" maxLength={2000} required autoFocus />
              <button type="submit">Skip it</button>
            </form>
          )}
        </li>
      ))}
    </ul>
  );
}

function DeadlineForm({ busy, onAdd }: { busy: boolean; onAdd: (body: { name: string; starts_at: string; hours: number }) => void }) {
  const [chosen, setChosen] = useState(0);
  const [name, hours] = DEADLINES[chosen] ?? ["", 24];
  return (
    <details>
      <summary>Start a deadline</summary>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const text = formText(event.currentTarget);
          onAdd({ name: text("name"), starts_at: new Date(text("start")).toISOString(), hours: Number(text("hours")) });
        }}
      >
        <label className="field">
          Example
          <select value={chosen} onChange={(event) => setChosen(Number(event.target.value))}>
            {DEADLINES.map(([text], index) => <option key={text} value={index}>{text}</option>)}
            <option value={DEADLINES.length}>Another one</option>
          </select>
        </label>
        <label className="field">Name<input key={`n${chosen}`} name="name" defaultValue={name} maxLength={200} required /></label>
        <label className="field">Hours<input key={`h${chosen}`} name="hours" type="number" min={1} max={8760} defaultValue={hours} required /></label>
        <label className="field">The clock started<input name="start" type="datetime-local" defaultValue={localInput(new Date())} required /></label>
        <button type="submit" disabled={busy}>Start</button>
        <p className="card__note">Which law or contract applies, and from when it counts, is for your organisation to decide.</p>
      </form>
    </details>
  );
}
