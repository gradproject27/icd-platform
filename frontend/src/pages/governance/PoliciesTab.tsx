import { useState } from "react";
import type { PolicyDocument } from "../../api/c1";
import { approvePolicy, changePolicy, draftPolicies, getPolicies } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge, Card, Empty, Loaded, NoticeLine } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";
import { Dialog } from "../../shell/Dialog";
import { TIERS } from "./words";

/** Policy, standard and procedure for each control, each traceable to its clauses. */
export function PoliciesTab() {
  const user = useCurrentUser();
  const mayWrite = can(user, "governance.write");
  const maySign = can(user, "governance.approve");
  const me = user.kind === "known" ? user.user : null;
  const { load, reload, setData } = useLoad(getPolicies, "the policies");
  const { busy, notice, run } = useAction();
  const [open, setOpen] = useState<PolicyDocument | null>(null);
  const done = (next: Parameters<typeof setData>[0]) => {
    setData(next);
    setOpen(null);
  };
  return (
    <Loaded load={load} reload={reload} what="the policies">
      {({ items, without }) => (
        <>
          <NoticeLine notice={open ? null : notice} />
          {mayWrite && without.length > 0 && (
            <Card title="Write the documents of a control" note="ICD fills in three drafts from its own fixed texts: the principle, what must be true, and the steps. Change them to fit your company.">
              <form
                className="row-actions"
                onSubmit={(event) => {
                  event.preventDefault();
                  void run(draftPolicies(formText(event.currentTarget)("control")), "Three drafts are ready. Another person approves them.", setData);
                }}
              >
                <select name="control" aria-label="Control">{without.map((one) => <option key={one.clause} value={one.clause}>{one.title}</option>)}</select>
                <button type="submit" className="button--primary" disabled={busy}>Draft</button>
              </form>
            </Card>
          )}
          {items.length === 0 ? (
            <Empty title="There are no policies yet">{without.length} controls wait for their documents.</Empty>
          ) : (
            <DataTable
              caption="Policies, standards and procedures"
              rows={items}
              rowKey={(one) => String(one.policy_id)}
              columns={
                [
                  { key: "title", header: "Document", rowHeader: true, renderCell: (one) => <>{one.title}<span className="cell-note">{TIERS[one.tier]}, version {one.version}, by {one.written_by}</span></> },
                  { key: "clauses", header: "Comes from", renderCell: (one) => <span title={one.clauses.map((clause) => `${clause.clause}: ${clause.title}`).join("\n")}>{one.clauses.map((clause) => clause.clause).join(", ")}</span> },
                  { key: "state", header: "State", renderCell: (one) => (one.approved_by ? <><Badge tone="ok">Approved</Badge><span className="cell-note">{one.approved_by}</span></> : <Badge tone="warn">Draft</Badge>) },
                  { key: "open", header: "Open", renderCell: (one) => <button type="button" aria-label={`Open ${one.title}`} onClick={() => setOpen(one)}>Open</button> },
                ] satisfies DataTableColumn<PolicyDocument>[]
              }
            />
          )}
          {open && (
            <Dialog title={open.title} onClose={() => setOpen(null)}>
              <form
                className="stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const text = formText(event.currentTarget);
                  void run(changePolicy(open.policy_id, { title: text("title"), body: text("body"), version: open.version }), "Saved. It needs a new approval.", done);
                }}
              >
                <label className="field">Title<input name="title" defaultValue={open.title} maxLength={300} required readOnly={!mayWrite} /></label>
                <label className="field">Text<textarea name="body" rows={14} defaultValue={open.body} maxLength={20000} required readOnly={!mayWrite} /></label>
                <NoticeLine notice={notice} />
                <span className="row-actions">
                  {mayWrite && <button type="submit" disabled={busy}>Save a new version</button>}
                  {maySign && !open.approved_by && open.written_by !== me && <button type="button" className="button--primary" disabled={busy} onClick={() => void run(approvePolicy(open.policy_id, open.version), "Approved.", done)}>Approve the saved version</button>}
                </span>
                {maySign && !open.approved_by && open.written_by === me && <p className="muted">You wrote this version, so another person must approve it.</p>}
              </form>
            </Dialog>
          )}
        </>
      )}
    </Loaded>
  );
}
