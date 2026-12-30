import { useState } from "react";
import type { ClauseMapping } from "../../api/c1";
import { decideMapping, getMappings, proposeMapping } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge, Chips, Loaded, NoticeLine, type Tone } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { Dialog } from "../../shell/Dialog";

type Relation = ClauseMapping["relation"];
const RELATIONS: Record<Relation, [Tone, string]> = {
  equivalent: ["ok", "Ask for the same"],
  overlapping: ["accent", "Overlap"],
  partial: ["warn", "One covers a part of the other"],
  conflicting: ["bad", "Conflict"],
};
const STATES: Record<ClauseMapping["state"], [Tone, string]> = { proposed: ["warn", "Waits for a decision"], approved: ["ok", "Approved"], rejected: ["quiet", "Rejected"] };

/** Clauses of two standards side by side. ICD proposes with reasons; a person decides. */
export function MappingsTab() {
  const user = useCurrentUser();
  const mayWrite = can(user, "governance.write");
  const me = user.kind === "known" ? user.user : null;
  const { load, reload, setData } = useLoad(getMappings, "the mappings");
  const { busy, notice, run } = useAction();
  const [state, setState] = useState<ClauseMapping["state"] | "">("proposed");
  const [deciding, setDeciding] = useState<ClauseMapping | null>(null);
  const [adding, setAdding] = useState(false);
  const [relation, setRelation] = useState<Relation>("overlapping");
  const close = () => {
    setDeciding(null);
    setAdding(false);
  };
  return (
    <Loaded load={load} reload={reload} what="the mappings">
      {(data) => (
        <>
          <NoticeLine notice={deciding || adding ? null : notice} />
          {data.open_conflicts > 0 && <p className="box box--warn" role="status">{data.open_conflicts} {data.open_conflicts === 1 ? "conflict between two rules waits" : "conflicts between two rules wait"} for a person. ICD never chooses between two laws.</p>}
          <Chips label="State" value={state} options={[["", "All", data.items.length], ...(["proposed", "approved", "rejected"] as const).map((key) => [key, STATES[key][1], data.items.filter((one) => one.state === key).length] as const)]} onChange={setState} />
          {mayWrite && <p><button type="button" onClick={() => setAdding(true)}>Propose a mapping</button></p>}
          <DataTable
            caption="Mappings between standards"
            rows={data.items.filter((one) => !state || one.state === state)}
            rowKey={(one) => `${one.source} ${one.target}`}
            columns={
              [
                { key: "source", header: "Clause", rowHeader: true, renderCell: (one) => <>{one.source}<span className="cell-note">{one.source_title}</span></> },
                { key: "target", header: "Clause of the other standard", renderCell: (one) => <>{one.target}<span className="cell-note">{one.target_title}</span></> },
                { key: "relation", header: "Relation", renderCell: (one) => <Badge tone={RELATIONS[one.relation][0]}>{RELATIONS[one.relation][1]}</Badge> },
                { key: "reason", header: "Reason and difference", renderCell: (one) => <>{one.reason}{one.difference && <span className="cell-note">Difference: {one.difference}</span>}<span className="cell-note">Proposed by {one.proposed_by ?? "ICD's library"}</span></> },
                {
                  key: "state",
                  header: "Decision",
                  renderCell: (one) => (
                    <>
                      <Badge tone={STATES[one.state][0]}>{STATES[one.state][1]}</Badge>
                      {one.decision && <span className="cell-note">{one.decision} ({one.decided_by})</span>}
                      {one.state === "proposed" && mayWrite && (one.proposed_by === me ? <span className="cell-note">You proposed it, so another person decides.</span> : <button type="button" aria-label={`Decide ${one.source} and ${one.target}`} onClick={() => setDeciding(one)}>Decide</button>)}
                    </>
                  ),
                },
              ] satisfies DataTableColumn<ClauseMapping>[]
            }
          />
          <details><summary>{data.specific.length} clauses are not connected to another standard by an approved mapping</summary><ul>{data.specific.map((one) => <li key={one.clause}>{one.clause}: {one.title}</li>)}</ul></details>
          {deciding && (
            <Dialog title={deciding.relation === "conflicting" ? "How do you handle this conflict?" : "Is this mapping right?"} onClose={close}>
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const approve = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") !== "reject";
                  void run(decideMapping({ source: deciding.source, target: deciding.target, approve, decision: formText(event.currentTarget)("decision") }), "Your decision is stored.", (next) => {
                    setData(next);
                    close();
                  });
                }}
              >
                <p><strong>{deciding.source}</strong>: {deciding.source_title}</p>
                <p><strong>{deciding.target}</strong>: {deciding.target_title}</p>
                <p>{deciding.reason} {deciding.difference}</p>
                <label className="field">{deciding.relation === "conflicting" ? "What will your company do?" : "Your reason"}<textarea name="decision" rows={3} maxLength={2000} required /></label>
                <NoticeLine notice={notice} />
                <span className="row-actions">
                  <button type="submit" className="button--primary" value="approve" disabled={busy}>Approve</button>
                  <button type="submit" className="button--quiet" value="reject" disabled={busy}>Reject</button>
                </span>
              </form>
            </Dialog>
          )}
          {adding && (
            <Dialog title="Propose a mapping" onClose={close}>
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const text = formText(event.currentTarget);
                  void run(proposeMapping({ source: text("source"), target: text("target"), relation, reason: text("reason"), difference: relation === "equivalent" ? null : text("difference") }), "Proposed. Another person decides.", (next) => {
                    setData(next);
                    close();
                  });
                }}
              >
                <label className="field">Clause, such as pci:6.3.3 or doc1:Article 7<input name="source" required maxLength={120} /></label>
                <label className="field">Clause of the other standard<input name="target" required maxLength={120} /></label>
                <label className="field">Relation<select value={relation} onChange={(event) => setRelation(event.target.value as Relation)}>{(Object.keys(RELATIONS) as Relation[]).map((key) => <option key={key} value={key}>{RELATIONS[key][1]}</option>)}</select></label>
                <label className="field">Why do they belong together?<textarea name="reason" rows={2} maxLength={2000} required /></label>
                {relation !== "equivalent" && <label className="field">What does one ask that the other does not?<textarea name="difference" rows={2} maxLength={2000} required /></label>}
                <NoticeLine notice={notice} />
                <button type="submit" className="button--primary" disabled={busy}>Propose</button>
              </form>
            </Dialog>
          )}
        </>
      )}
    </Loaded>
  );
}
