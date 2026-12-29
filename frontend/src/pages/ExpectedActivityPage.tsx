import { useState } from "react";
import type { ExpectedActivityInput } from "../api/c1";
import { addExpected, endExpected, getExpected } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { Badge, Empty, Loaded, NoticeLine, PageHeader } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { ENTITY_LABELS, PAGE_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";
import { useRules } from "../soc/rules";

const FIELDS = ["host", "src_ip", "user"] as const;

/** Activity that the team has explained, such as an approved scanner. It marks alerts; it deletes none. */
export function ExpectedActivityPage() {
  const mayManage = can(useCurrentUser(), "detection.manage");
  const { load, reload, setData } = useLoad(getExpected, "the expected activity");
  const { busy, notice, run } = useAction();
  const filters = useUrlFilters();
  const prefill = FIELDS.find((field) => field === filters.get("field"));
  const [adding, setAdding] = useState(Boolean(prefill));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.expected} actions={mayManage && <button type="button" className="button--primary" onClick={() => setAdding(true)}>Add expected activity</button>}>
        What your team has explained, for example an approved scanner. Its alerts are marked, not deleted, and the incidents keep their risk.
      </PageHeader>
      <NoticeLine notice={notice} />
      <Loaded load={load} reload={reload} what="the expected activity">
        {({ items }) =>
          items.length === 0 ? (
            <Empty title="Nothing is marked as expected">A Security Manager can explain one host, address or account, for at most a limited time.</Empty>
          ) : (
            <DataTable
              caption="Expected activity"
              rows={items}
              rowKey={(entry) => String(entry.entry_id)}
              columns={
                [
                  { key: "value", header: "Activity of", rowHeader: true, renderCell: (entry) => <><span className="mono">{entry.value}</span><span className="cell-note">{ENTITY_LABELS[entry.field]}</span></> },
                  { key: "rule", header: "Rule", renderCell: (entry) => entry.rule_id ?? "Every rule" },
                  { key: "reason", header: "Why", renderCell: (entry) => <>{entry.reason}<span className="cell-note">{entry.created_by}, {formatLocalDateTime(entry.created_at)}</span></> },
                  { key: "alerts", header: "Alerts marked", renderCell: (entry) => <span className="num">{entry.alert_count}</span> },
                  { key: "until", header: "Until", renderCell: (entry) => formatLocalDateTime(entry.expires_at) },
                  { key: "state", header: "State", renderCell: (entry) => <Badge tone={entry.active ? "ok" : "quiet"}>{entry.active ? "Active" : entry.ended_by ? `Ended by ${entry.ended_by}` : "Expired"}</Badge> },
                  ...(mayManage
                    ? [{
                        key: "end",
                        header: "Action",
                        renderCell: (entry: (typeof items)[number]) =>
                          entry.active && (
                            <button type="button" disabled={busy} aria-label={`End ${entry.value}`} onClick={() => void run(endExpected(entry.entry_id), `${entry.value} is no longer expected.`, setData)}>
                              End it
                            </button>
                          ),
                      }]
                    : []),
                ] satisfies DataTableColumn<(typeof items)[number]>[]
              }
            />
          )
        }
      </Loaded>
      {adding && mayManage && (
        <AddDialog
          start={{ field: prefill ?? "host", value: filters.get("value"), rule: filters.get("rule") }}
          onClose={() => setAdding(false)}
          onAdd={(entry) => run(addExpected(entry), `${entry.value} is marked as expected.`, (list) => {
            setData(list);
            setAdding(false);
          })}
          busy={busy}
          notice={<NoticeLine notice={notice?.bad ? notice : null} />}
        />
      )}
    </section>
  );
}

function AddDialog({ start, onClose, onAdd, busy, notice }: {
  start: { field: (typeof FIELDS)[number]; value: string; rule: string };
  onClose: () => void;
  onAdd: (entry: ExpectedActivityInput) => void;
  busy: boolean;
  notice: React.ReactNode;
}) {
  const { load } = useRules();
  return (
    <Dialog title="Add expected activity" onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          const text = formText(event.currentTarget);
          onAdd({ field: text("field") as (typeof FIELDS)[number], value: text("value"), rule_id: text("rule") || null, reason: text("reason"), days: Number(text("days")) });
        }}
      >
        {notice}
        <label className="field">
          Kind
          <select name="field" defaultValue={start.field}>
            {FIELDS.map((field) => <option key={field} value={field}>{ENTITY_LABELS[field]}</option>)}
          </select>
        </label>
        <label className="field">
          Value
          <input name="value" defaultValue={start.value} maxLength={255} required />
        </label>
        <label className="field">
          Rule
          <select key={load.kind} name="rule" defaultValue={start.rule}>
            <option value="">Every rule</option>
            {load.kind === "ready" && load.data.items.map((rule) => <option key={rule.rule_id} value={rule.rule_id}>{rule.title}</option>)}
          </select>
        </label>
        <label className="field">
          For how many days
          <input name="days" type="number" min={1} max={180} defaultValue={30} required />
        </label>
        <label className="field">
          Why it is expected
          <textarea name="reason" rows={2} maxLength={1000} required />
        </label>
        <div className="row-actions">
          <button type="submit" className="button--primary" disabled={busy}>Add</button>
          <button type="button" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Dialog>
  );
}
