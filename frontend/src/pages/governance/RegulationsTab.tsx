import { useState } from "react";
import type { Regulation, RegulationClause } from "../../api/c1";
import { addRegulation, getRegulation, getRegulations, reviewClauses } from "../../api/grc";
import { can, useCurrentUser } from "../../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../../components/DataTable";
import { Badge, Card, Empty, Loaded, NoticeLine, type Tone } from "../../components/Page";
import { formText, useAction } from "../../hooks/useAction";
import { useLoad } from "../../hooks/useLoad";

const STATES: Record<RegulationClause["state"], [Tone, string]> = { found: ["warn", "Not checked"], confirmed: ["ok", "Confirmed"], rejected: ["quiet", "Rejected"] };

function Articles({ regulationId, mayWrite, onChange }: { regulationId: number; mayWrite: boolean; onChange: () => void }) {
  const { load, reload, setData } = useLoad((signal) => getRegulation(regulationId, signal), "the articles", String(regulationId));
  const { busy, notice, run } = useAction();
  const review = (ids: number[], confirm: boolean) =>
    void run(reviewClauses(regulationId, ids, confirm), "Stored.", (next) => {
      setData(next);
      onChange();
    });
  return (
    <Loaded load={load} reload={reload} what="the articles">
      {({ regulation, clauses }) => {
        const waiting = clauses.filter((one) => one.state === "found").map((one) => one.clause_id);
        return (
          <Card title={regulation.title} note={`Compare each article with ${regulation.filename}. Only a confirmed article can be linked to a control.`} action={mayWrite && waiting.length > 0 && <button type="button" disabled={busy} onClick={() => review(waiting, true)}>I have compared all {waiting.length}: confirm them</button>}>
            <NoticeLine notice={notice} />
            <DataTable
              caption={`Articles of ${regulation.title}`}
              rows={clauses}
              rowKey={(one) => String(one.clause_id)}
              columns={
                [
                  { key: "ref", header: "Article", rowHeader: true, renderCell: (one) => <>{one.ref}<span className="cell-note">Page {one.page}</span></> },
                  { key: "text", header: "Text as ICD read it", renderCell: (one) => (one.text.length > 300 ? <details><summary>{one.text.slice(0, 200)}…</summary>{one.text}</details> : one.text) },
                  { key: "duties", header: "Duties found", renderCell: (one) => (one.duties.length ? <ul>{one.duties.map((duty) => <li key={duty.text}><strong>{duty.kind === "must" ? "Must" : "Must not"}</strong>: {duty.text}</li>)}</ul> : <span className="muted">None</span>) },
                  { key: "state", header: "State", renderCell: (one) => <><Badge tone={STATES[one.state][0]}>{STATES[one.state][1]}</Badge>{one.reviewed_by && <span className="cell-note">{one.reviewed_by}</span>}</> },
                  ...(mayWrite ? [{ key: "act", header: "Check", renderCell: (one: RegulationClause) => <span className="row-actions">{one.state !== "confirmed" && <button type="button" aria-label={`Confirm ${one.ref}`} disabled={busy} onClick={() => review([one.clause_id], true)}>Confirm</button>}{one.state !== "rejected" && <button type="button" className="button--quiet" aria-label={`Reject ${one.ref}`} disabled={busy} onClick={() => review([one.clause_id], false)}>Reject</button>}</span> }] : []),
                ] satisfies DataTableColumn<RegulationClause>[]
              }
            />
          </Card>
        );
      }}
    </Loaded>
  );
}

/** A law that ICD has never seen: read from its PDF by fixed rules, then checked by a person. */
export function RegulationsTab() {
  const mayWrite = can(useCurrentUser(), "governance.write");
  const { load, reload } = useLoad(getRegulations, "the regulations");
  const { busy, notice, run } = useAction();
  const [open, setOpen] = useState<number | null>(null);
  return (
    <>
      {mayWrite && (
        <Card title="Add a regulation" note="A PDF with text of up to 10 MB, in English or Arabic. A scan cannot be read. No AI reads it: ICD looks for headings such as Article 7 and words such as shall and must.">
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const text = formText(form);
              const file = new FormData(form).get("file") as File;
              void run(addRegulation(file, text("title"), text("issuer")), (next) => `${next.clauses.length} articles were found. Check them against the PDF.`, (next) => {
                form.reset();
                setOpen(next.regulation.regulation_id);
                reload();
              });
            }}
          >
            <label className="field">PDF<input type="file" name="file" accept="application/pdf,.pdf" required /></label>
            <label className="field">Title<input name="title" required maxLength={200} /></label>
            <label className="field">Who issued it?<input name="issuer" maxLength={200} /></label>
            <NoticeLine notice={notice} />
            <button type="submit" className="button--primary" disabled={busy}>{busy ? "Reading…" : "Read it"}</button>
          </form>
        </Card>
      )}
      <Loaded load={load} reload={reload} what="the regulations">
        {({ items }) =>
          items.length === 0 ? (
            <Empty title="No regulation was added">The library of ICD has seven laws and standards. Add another one as PDF.</Empty>
          ) : (
            <DataTable
              caption="Regulations that people added"
              rows={items}
              rowKey={(one) => String(one.regulation_id)}
              columns={
                [
                  { key: "title", header: "Regulation", rowHeader: true, renderCell: (one) => <>{one.title}<span className="cell-note">{one.issuer ?? "Issuer not given"}, {one.filename}, {one.pages} pages, by {one.added_by}</span></> },
                  { key: "clauses", header: "Articles", renderCell: (one) => one.clauses },
                  { key: "duties", header: "Duties", renderCell: (one) => one.duties },
                  { key: "waiting", header: "Not checked", renderCell: (one) => (one.waiting ? <Badge tone="warn">{one.waiting}</Badge> : "0") },
                  { key: "open", header: "Open", renderCell: (one) => <button type="button" aria-label={`Open ${one.title}`} onClick={() => setOpen(one.regulation_id)}>Open</button> },
                ] satisfies DataTableColumn<Regulation>[]
              }
            />
          )
        }
      </Loaded>
      {open !== null && <Articles regulationId={open} mayWrite={mayWrite} onChange={reload} />}
    </>
  );
}
