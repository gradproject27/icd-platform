import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import type { Playbook, PlaybookInput } from "../api/c1";
import type { RiskLevel } from "../api/contracts";
import { createPlaybook, listPlaybooks, updatePlaybook } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { Badge, Card, Empty, Loaded, NoticeLine, PageHeader } from "../components/Page";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { RISK_LEVEL_LABELS } from "../labels";
import { scopeText } from "../soc/playbooks";

type Step = PlaybookInput["steps"][number];

export function PlaybookPage() {
  const { playbookId = "" } = useParams();
  const mayManage = can(useCurrentUser(), "soc.manage");
  const navigate = useNavigate();
  const isNew = playbookId === "new";
  const { load, reload } = useLoad((signal) => listPlaybooks(signal), "the playbook", playbookId);
  const [editing, setEditing] = useState(false);
  if (isNew) {
    return mayManage ? (
      <section>
        <PageHeader title="New playbook">Describe who does what, in order. Decisions about a response stay on the incident's decision page.</PageHeader>
        <Editor onSaved={(saved) => navigate(`/playbooks/${encodeURIComponent(saved.playbook_id)}`)} onCancel={() => navigate("/playbooks")} />
      </section>
    ) : (
      <Empty title="Only a Security Manager writes playbooks"><Link to="/playbooks">All playbooks</Link></Empty>
    );
  }
  return (
    <Loaded load={load} reload={reload} what="the playbook">
      {({ items }) => {
        const playbook = items.find((item) => item.playbook_id === playbookId);
        if (!playbook) return <Empty title={`There is no playbook ${playbookId}`}><Link to="/playbooks">All playbooks</Link></Empty>;
        const on = playbook.enabled ?? true;
        return (
          <section>
            <PageHeader title={playbook.name} actions={mayManage && !editing && <button type="button" className="button--primary" onClick={() => setEditing(true)}>Edit</button>}>
              {playbook.description}
            </PageHeader>
            {editing ? (
              <Editor
                key={playbook.version}
                playbook={playbook}
                onCancel={() => setEditing(false)}
                onSaved={() => {
                  setEditing(false);
                  reload();
                }}
              />
            ) : (
              <>
                <p className="rule-card__facts"><Badge tone={on ? "ok" : "warn"}>{on ? "In use" : "Switched off"}</Badge> <Badge tone="violet">{scopeText(playbook)}</Badge> <span className="muted">Version {playbook.version}</span></p>
                <Card title="Steps" note="Started from the tab Tasks and playbooks of an incident">
                  <ol className="steps">
                    {playbook.steps.map((step, index) => (
                      <li key={index}>
                        <span className="steps__number" aria-hidden="true">{index + 1}</span>
                        <span>{step.title}</span>
                        <Badge tone={step.kind === "decision" ? "warn" : "quiet"}>{step.kind === "decision" ? "Decision by a person" : "Task"}</Badge>
                      </li>
                    ))}
                  </ol>
                </Card>
              </>
            )}
          </section>
        );
      }}
    </Loaded>
  );
}

function Editor({ playbook, onSaved, onCancel }: { playbook?: Playbook; onSaved: (saved: Playbook) => void; onCancel: () => void }) {
  const { busy, notice, run } = useAction();
  const [steps, setSteps] = useState<(Step & { key: number })[]>(() => (playbook?.steps ?? [{ kind: "manual", title: "" }]).map((step, key) => ({ ...step, key })));
  const edit = (key: number, change: Partial<Step>) => setSteps((list) => list.map((step) => (step.key === key ? { ...step, ...change } : step)));
  const move = (index: number, by: number) =>
    setSteps((list) => {
      const next = [...list];
      const [step] = next.splice(index, 1);
      if (step) next.splice(index + by, 0, step);
      return next;
    });
  return (
    <form
      className="panel card"
      onSubmit={(event) => {
        event.preventDefault();
        const text = formText(event.currentTarget);
        const body: PlaybookInput = {
          name: text("name"),
          description: text("description"),
          enabled: playbook?.enabled ?? true,
          applies_to: { incident_types: text("types").split(",").map((type) => type.trim()).filter(Boolean), min_level: (text("level") || null) as RiskLevel | null },
          steps: steps.map(({ kind, title }) => ({ kind, title: title.trim() })) as PlaybookInput["steps"],
        };
        void run(playbook ? updatePlaybook(playbook.playbook_id, playbook.version, body) : createPlaybook(body), "Saved.", onSaved);
      }}
    >
      <div className="panel__body stack">
        <NoticeLine notice={notice} />
        <label className="field">Name<input name="name" defaultValue={playbook?.name} maxLength={120} required /></label>
        <label className="field">What it is for<textarea name="description" rows={2} defaultValue={playbook?.description} maxLength={2000} required /></label>
        <label className="field">Incident types, separated by commas (empty: every type)<input name="types" defaultValue={playbook?.applies_to.incident_types?.join(", ")} /></label>
        <label className="field">
          From which risk level
          <select name="level" defaultValue={playbook?.applies_to.min_level ?? ""}>
            <option value="">Every level</option>
            {(["low", "medium", "high"] as const).map((level) => <option key={level} value={level}>{RISK_LEVEL_LABELS[level]}</option>)}
          </select>
        </label>
        <fieldset className="step-editor">
          <legend>Steps</legend>
          <ol>
            {steps.map((step, index) => (
              <li key={step.key}>
                <input aria-label={`Step ${index + 1}`} value={step.title} maxLength={300} required onChange={(event) => edit(step.key, { title: event.target.value })} />
                <select aria-label={`Kind of step ${index + 1}`} value={step.kind ?? "manual"} onChange={(event) => edit(step.key, { kind: event.target.value as Step["kind"] })}>
                  <option value="manual">Task</option>
                  <option value="decision">Decision by a person</option>
                </select>
                <button type="button" className="button--quiet" aria-label={`Move step ${index + 1} up`} disabled={index === 0} onClick={() => move(index, -1)}>↑</button>
                <button type="button" className="button--quiet" aria-label={`Move step ${index + 1} down`} disabled={index === steps.length - 1} onClick={() => move(index, 1)}>↓</button>
                <button type="button" className="button--quiet" aria-label={`Remove step ${index + 1}`} disabled={steps.length === 1} onClick={() => setSteps((list) => list.filter((item) => item.key !== step.key))}>Remove</button>
              </li>
            ))}
          </ol>
          <button type="button" disabled={steps.length >= 40} onClick={() => setSteps((list) => [...list, { kind: "manual", title: "", key: Math.max(...list.map((step) => step.key)) + 1 }])}>Add a step</button>
        </fieldset>
        <div className="row-actions">
          <button type="submit" className="button--primary" disabled={busy}>Save</button>
          <button type="button" onClick={onCancel}>Cancel</button>
        </div>
        {playbook && <p className="card__note">Saving makes version {playbook.version + 1}. Runs that have started keep the steps they started with.</p>}
      </div>
    </form>
  );
}
