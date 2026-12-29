import { useState } from "react";
import type { ReviewedAccount } from "../api/c1";
import { getAccessReview, recordReview } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { Badge, Loaded, NoticeLine, PageHeader, Stat, StatRow } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS, ROLE_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";

/** The accounts of ICD itself. ICD knows no directory, so it cannot review accounts elsewhere. */
export function AccessReviewPage() {
  const mayReview = can(useCurrentUser(), "users.manage");
  const { load, reload, setData } = useLoad(getAccessReview, "the access review");
  const { busy, notice, run } = useAction();
  const [open, setOpen] = useState<ReviewedAccount | null>(null);
  return (
    <section>
      <PageHeader title={PAGE_LABELS.accessReview}>Does everybody still need their account and role in ICD? This covers the accounts of ICD, not those of your other systems.</PageHeader>
      <NoticeLine notice={open ? null : notice} />
      <Loaded load={load} reload={reload} what="the accounts">
        {({ items }) => (
          <>
            <StatRow>
              <Stat label="Accounts" value={items.length} tone="accent" />
              <Stat label="Need a look" value={items.filter((item) => item.attention.length > 0).length} tone="warn" />
              <Stat label="Disabled" value={items.filter((item) => item.disabled).length} />
            </StatRow>
            <DataTable
              caption="Accounts to review"
              rows={items}
              rowKey={(item) => item.username}
              columns={
                [
                  { key: "user", header: "Account", rowHeader: true, renderCell: (item) => <><span className="mono">{item.username}</span><span className="cell-note">{ROLE_LABELS[item.role]}{item.disabled && ", disabled"}</span></> },
                  { key: "seen", header: "Last active", renderCell: (item) => (item.last_seen_at ? <RelativeAbsoluteTime iso={item.last_seen_at} /> : "Never") },
                  { key: "attention", header: "Look at", renderCell: (item) => (item.attention.length ? item.attention.map((text) => <Badge key={text} tone="warn">{text}</Badge>) : <span className="muted">Nothing</span>) },
                  { key: "review", header: "Last review", renderCell: (item) => (item.reviewed_at ? <>{item.outcome === "keep" ? "Keep as it is" : "Needs a change"}<span className="cell-note">{item.reviewed_by}, {formatLocalDateTime(item.reviewed_at).slice(0, 10)}{item.note && `: ${item.note}`}</span></> : "Never") },
                  ...(mayReview ? [{ key: "do", header: "Action", renderCell: (item: ReviewedAccount) => <button type="button" aria-label={`Review ${item.username}`} onClick={() => setOpen(item)}>Review</button> }] : []),
                ] satisfies DataTableColumn<ReviewedAccount>[]
              }
            />
          </>
        )}
      </Loaded>
      {open && (
        <Dialog title={`Review ${open.username}`} onClose={() => setOpen(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(recordReview({ username: open.username, outcome: text("outcome") as "keep" | "change", note: text("note") || null }), `The review of ${open.username} is recorded.`, (list) => {
                setData(list);
                setOpen(null);
              });
            }}
          >
            <NoticeLine notice={notice} />
            <fieldset>
              <legend>{ROLE_LABELS[open.role]}</legend>
              <label className="field--check"><input type="radio" name="outcome" value="keep" defaultChecked /> The person still needs this account and role</label>
              <label className="field--check"><input type="radio" name="outcome" value="change" /> The role must change or the account must go</label>
            </fieldset>
            <label className="field">Note<textarea name="note" rows={2} maxLength={1000} /></label>
            <p className="card__note">A review is only recorded. You change the account on the Users page.</p>
            <button type="submit" className="button--primary" disabled={busy}>Record</button>
          </form>
        </Dialog>
      )}
    </section>
  );
}
