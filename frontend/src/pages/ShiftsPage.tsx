import { getShifts, handOver } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { IconClock } from "../components/icons";
import { Card, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";

const FIGURES: Record<string, string> = {
  new_incidents: "New incidents",
  decisions: "Decisions",
  open_incidents: "Open incidents",
  awaiting_decision: "Waiting for a decision",
  without_owner: "Without an owner",
  open_tasks: "Open tasks",
};
/** The value of a datetime-local field, in the reader's time zone. */
const localInput = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);

export function ShiftsPage() {
  const mayWrite = can(useCurrentUser(), "cases.work");
  const { load, reload, setData } = useLoad(getShifts, "the shifts");
  const { busy, notice, run } = useAction();
  const now = new Date();
  return (
    <section>
      <PageHeader title={PAGE_LABELS.shifts}>What the next person must know. ICD adds the figures; a handover cannot be changed afterwards.</PageHeader>
      <Loaded load={load} reload={reload} what="the shifts">
        {({ items, now: figures }) => (
          <>
            <StatRow>{Object.entries(FIGURES).map(([key, label]) => <Stat key={key} label={label} value={figures[key] ?? 0} note={key === "new_incidents" || key === "decisions" ? "Last 8 hours" : "Now"} />)}</StatRow>
            {mayWrite && (
              <Card title="Hand over">
                <form
                  className="stack"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const form = event.currentTarget;
                    const text = formText(form);
                    void run(handOver({ starts_at: new Date(text("from")).toISOString(), ends_at: new Date(text("to")).toISOString(), summary: text("summary") }), "Handed over.", (list) => {
                      form.reset();
                      setData(list);
                    });
                  }}
                >
                  <NoticeLine notice={notice} />
                  <div className="toolbar toolbar--fields">
                    <label className="field">From<input name="from" type="datetime-local" defaultValue={localInput(new Date(now.getTime() - 8 * 3_600_000))} required /></label>
                    <label className="field">To<input name="to" type="datetime-local" defaultValue={localInput(now)} required /></label>
                  </div>
                  <label className="field">What is open, what to watch<textarea name="summary" rows={4} maxLength={5000} required /></label>
                  <button type="submit" className="button--primary" disabled={busy}>Hand over</button>
                </form>
              </Card>
            )}
            <h2>Earlier handovers</h2>
            {items.length === 0 && <Empty title="Nobody has handed over yet" icon={<IconClock />} />}
            {items.map((item) => (
              <Card key={item.handover_id} title={item.author} note={`${formatLocalDateTime(item.starts_at).slice(0, 16)} to ${formatLocalDateTime(item.ends_at).slice(0, 16)}`}>
                <p className="notes__body">{item.summary}</p>
                <p className="card__note">{Object.entries(FIGURES).filter(([key]) => item.figures[key] !== undefined).map(([key, label]) => `${label}: ${item.figures[key]}`).join(" · ")}</p>
              </Card>
            ))}
          </>
        )}
      </Loaded>
    </section>
  );
}
