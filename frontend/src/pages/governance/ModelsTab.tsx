import { useState } from "react";
import type { AiModel } from "../../api/c1";
import { approveAiModel, describeAiModel, getAiModels } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { Badge, Card, Empty, Loaded, NoticeLine } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { Dialog } from "../../shell/Dialog";
import { MODEL_FIELDS } from "./words";

/** Every AI model that wrote something in ICD: who answers for it, its limits, and its approval. */
export function ModelsTab() {
  const user = useCurrentUser();
  const mayWrite = can(user, "governance.write");
  const maySign = can(user, "governance.approve");
  const me = user.kind === "known" ? user.user : null;
  const { load, reload, setData } = useLoad(getAiModels, "the AI models");
  const { busy, notice, run } = useAction();
  const [editing, setEditing] = useState<AiModel | "new" | null>(null);
  const one = editing === "new" ? null : editing;
  return (
    <Loaded load={load} reload={reload} what="the AI models">
      {({ items, suggestion }) => (
        <>
          <NoticeLine notice={editing ? null : notice} />
          <p className="muted">ICD finds each model that has written a report. An approval says who answers for the model; it does not switch it on or off. No model in ICD can set a risk or start a response.</p>
          {mayWrite && <p><button type="button" onClick={() => setEditing("new")}>Describe a model before it is used</button></p>}
          {items.length === 0 && <Empty title="No model has written a report yet" />}
          {items.map((model) => (
            <Card
              key={model.model_id}
              title={model.model_id}
              note={`${model.reports} reports. Prompts: ${model.prompt_versions.join(", ") || "none used"}`}
              action={
                <span className="row-actions">
                  {mayWrite && <button type="button" aria-label={`Describe ${model.model_id}`} onClick={() => setEditing(model)}>{model.text ? "Change" : "Describe it"}</button>}
                  {maySign && model.text && !model.approved_by && model.written_by !== me && <button type="button" className="button--primary" disabled={busy} onClick={() => void run(approveAiModel(model.model_id, model.version), "Approved.", setData)}>Approve</button>}
                </span>
              }
            >
              <p>{model.problem ? <Badge tone="warn">{model.problem}</Badge> : <Badge tone="ok">Approved by {model.approved_by}</Badge>}</p>
              {model.text && !model.approved_by && model.written_by === me && <p className="muted">You described it, so another person must approve it.</p>}
              {model.text && <dl className="stacked-list">{MODEL_FIELDS.map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{model.text![key]}</dd></div>)}</dl>}
            </Card>
          ))}
          {editing && (
            <Dialog title={one ? one.model_id : "Describe a model"} onClose={() => setEditing(null)}>
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const text = formText(event.currentTarget);
                  const fields = Object.fromEntries(MODEL_FIELDS.map(([key]) => [key, text(key)])) as Record<(typeof MODEL_FIELDS)[number][0], string>;
                  void run(describeAiModel({ ...fields, model_id: one?.model_id ?? text("model_id"), version: one?.version ?? 0 }), "Saved. Another person approves it.", (next) => {
                    setData(next);
                    setEditing(null);
                  });
                }}
              >
                {!one && <label className="field">Name of the model<input name="model_id" required maxLength={200} /></label>}
                {MODEL_FIELDS.map(([key, label]) => (
                  <label key={key} className="field">{label}{key === "owner" ? <input name={key} required maxLength={120} defaultValue={one?.text?.owner ?? ""} /> : <textarea name={key} rows={3} required maxLength={2000} defaultValue={(one?.text ?? suggestion)[key]} />}</label>
                ))}
                <NoticeLine notice={notice} />
                <button type="submit" className="button--primary" disabled={busy}>Save</button>
              </form>
            </Dialog>
          )}
        </>
      )}
    </Loaded>
  );
}
