import { useState } from "react";
import type { CsirtRole } from "../api/c1";
import { getTeamRoles, setTeamRole } from "../api/grc";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { Loaded, NoticeLine, PageHeader } from "../components/Page";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";

/** Who holds which role when something serious happens, and when each of them is called. */
export function ResponseTeamPage() {
  const mayEdit = can(useCurrentUser(), "soc.manage");
  const { load, reload, setData } = useLoad(getTeamRoles, "the response team");
  const { busy, notice, run } = useAction();
  const [editing, setEditing] = useState<CsirtRole | null>(null);
  return (
    <section>
      <PageHeader title={PAGE_LABELS.responseTeam}>
        The six roles of the incident response team. An incident shows who to call now; ICD calls nobody by itself.
      </PageHeader>
      <NoticeLine notice={editing ? null : notice} />
      <Loaded load={load} reload={reload} what="the response team">
        {({ items }) => (
          <DataTable
            caption="Roles of the response team"
            rows={items}
            rowKey={(role) => role.role}
            columns={
              [
                { key: "role", header: "Role", rowHeader: true, renderCell: (role) => <>{role.title}<span className="cell-note">{role.duty}</span></> },
                { key: "called", header: "Called for", renderCell: (role) => role.called },
                { key: "person", header: "Person", renderCell: (role) => role.person ?? <span className="muted">Nobody is named</span> },
                { key: "deputy", header: "Deputy", renderCell: (role) => role.deputy ?? "-" },
                { key: "contact", header: "How to reach", renderCell: (role) => role.contact ?? "-" },
                ...(mayEdit ? [{ key: "edit", header: "Change", renderCell: (role: CsirtRole) => <button type="button" aria-label={`Change ${role.title}`} onClick={() => setEditing(role)}>Change</button> }] : []),
              ] satisfies DataTableColumn<CsirtRole>[]
            }
          />
        )}
      </Loaded>
      {editing && (
        <Dialog title={editing.title} onClose={() => setEditing(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              const body = { person: text("person"), deputy: text("deputy") || null, contact: text("contact") };
              void run(setTeamRole(editing.role, body), "Saved.", (roles) => {
                setData(roles);
                setEditing(null);
              });
            }}
          >
            <label className="field">Person<input name="person" maxLength={120} defaultValue={editing.person ?? ""} required autoFocus /></label>
            <label className="field">Deputy<input name="deputy" maxLength={120} defaultValue={editing.deputy ?? ""} /></label>
            <label className="field">How to reach this person, at night too<input name="contact" maxLength={300} defaultValue={editing.contact ?? ""} required /></label>
            <NoticeLine notice={notice} />
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
    </section>
  );
}
