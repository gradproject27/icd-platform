import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import type { Indicator, IndicatorInput, Severity } from "../api/c1";
import { addIndicator, importIndicators, listIndicators, switchIndicator, type Purpose } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter } from "../components/Filters";
import { IconDecoy, IconGlobe } from "../components/icons";
import { ImportDialog } from "../components/ImportDialog";
import { Badge, Card, Chips, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow } from "../components/Page";
import { Pager } from "../components/Pager";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS, SEVERITY_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";
import { huntFor, KIND_LABELS } from "../soc/indicators";

const KINDS = Object.keys(KIND_LABELS) as Indicator["kind"][];
const DECOY_KINDS: Indicator["kind"][] = ["user", "host", "ip"];
const TEXT = {
  threat: {
    title: PAGE_LABELS.threatIntel,
    intro: "Known bad addresses, domains and files, and whether they appear in your logs. ICD looks only in its own list and asks no outside service.",
    add: "Add an indicator",
    noun: "indicators",
    icon: <IconGlobe />,
    empty: "No indicator is stored yet",
    hint: "Add one, or import a list as CSV. ICD then shows where each value was seen, also in logs that are already stored.",
  },
  decoy: {
    title: PAGE_LABELS.decoys,
    intro: "Accounts, hosts and addresses that exist only as bait. Nobody has a reason to use them, so any use deserves a look.",
    add: "Add a decoy",
    noun: "decoys",
    icon: <IconDecoy />,
    empty: "No decoy is registered",
    hint: "Create the bait on your own system first, for example a disabled account with an inviting name. Then register it here.",
  },
} as const;

export const ThreatIntelPage = () => <IndicatorList purpose="threat" />;
export const DecoysPage = () => <IndicatorList purpose="decoy" />;

const PAGE_SIZE = 50;

function IndicatorList({ purpose }: { purpose: Purpose }) {
  const words = TEXT[purpose];
  const mayWrite = can(useCurrentUser(), "intel.write");
  const mayHunt = can(useCurrentUser(), "incidents.read_raw");
  const filters = useUrlFilters();
  const kind = oneOf(filters.get("kind"), KINDS);
  const query = { purpose, kind, q: filters.get("q"), active_only: filters.get("all") !== "yes", limit: PAGE_SIZE, offset: filters.offset };
  const { load, reload } = useLoad((signal) => listIndicators(query, signal), `the ${words.noun}`, JSON.stringify(query));
  const { busy, notice, run } = useAction();
  const [dialog, setDialog] = useState<"add" | "import" | null>(null);
  const kinds = purpose === "decoy" ? DECOY_KINDS : KINDS;

  return (
    <section>
      <PageHeader
        title={words.title}
        actions={
          mayWrite && (
            <>
              {purpose === "threat" && <button type="button" onClick={() => setDialog("import")}>Import a list</button>}
              <button type="button" className="button--primary" onClick={() => setDialog("add")}>{words.add}</button>
            </>
          )
        }
      >
        {words.intro}
      </PageHeader>
      <NoticeLine notice={dialog ? null : notice} />
      <Loaded load={load} reload={reload} what={`the ${words.noun}`}>
        {(page) => (
          <>
            <StatRow>
              <Stat label="In use" value={page.active} note={`Active ${words.noun}`} tone="accent" />
              <Stat label="Seen in your logs" value={page.seen} note={purpose === "decoy" ? "On this page: somebody touched the bait" : "On this page: at least one event"} tone="bad" />
              <Stat label="In this list" value={page.total} note="After the filters" />
            </StatRow>
            <div className="toolbar">
              <SearchFilter name={`Find ${words.noun}`} label="Value, source or note" value={filters.get("q")} onSearch={(text) => filters.set("q", text)} />
              <label className="field--check">
                <input type="checkbox" checked={!query.active_only} onChange={(event) => filters.set("all", event.target.checked ? "yes" : null)} /> Also switched off and expired
              </label>
            </div>
            <Chips label="Kind" value={kind ?? ""} options={[["", "All"], ...kinds.map((key) => [key, KIND_LABELS[key]] as const)]} onChange={(value) => filters.set("kind", value)} />
            <Card title={purpose === "decoy" ? "Decoys" : "Indicators of compromise"}>
              {page.items.length === 0 ? (
                <Empty title={kind || query.q ? "Nothing matches these filters" : words.empty} icon={words.icon}>{words.hint}</Empty>
              ) : (
                <DataTable
                  caption={words.title}
                  rows={page.items}
                  rowKey={(item) => String(item.indicator_id)}
                  columns={
                    [
                      { key: "value", header: "Value", rowHeader: true, renderCell: (item) => <><span className="mono break">{item.value}</span><span className="cell-note">{KIND_LABELS[item.kind]}{item.note && `: ${item.note}`}</span></> },
                      { key: "severity", header: "Severity", renderCell: (item) => <AlertSeverity severity={item.severity} /> },
                      {
                        key: "seen",
                        header: "Seen in your logs",
                        renderCell: (item) =>
                          item.sightings === null ? (
                            <span className="muted">Not searched for this kind</span>
                          ) : item.sightings === 0 ? (
                            "Never"
                          ) : (
                            <>
                              {mayHunt ? <Link to={huntFor(item)}>{counted(item.sightings, "event")}</Link> : counted(item.sightings, "event")}
                              {item.last_seen_at && <span className="cell-note">Last <RelativeAbsoluteTime iso={item.last_seen_at} /></span>}
                            </>
                          ),
                      },
                      { key: "source", header: "From", renderCell: (item) => <>{item.source}<span className="cell-note">{item.created_by}, {formatLocalDateTime(item.created_at).slice(0, 10)}</span></> },
                      { key: "until", header: "Valid until", renderCell: (item) => (item.valid_until ? formatLocalDateTime(item.valid_until).slice(0, 10) : "No end") },
                      {
                        key: "state",
                        header: "State",
                        renderCell: (item) => (
                          <>
                            <Badge tone={item.active ? "ok" : "quiet"}>{item.active ? "In use" : "Not in use"}</Badge>{" "}
                            {mayWrite && (
                              <button type="button" className="button--quiet" disabled={busy} aria-label={`${item.active ? "Stop using" : "Use"} ${item.value}`} onClick={() => void run(switchIndicator(item.indicator_id, !item.active), `${item.value} is ${item.active ? "no longer" : "again"} in use.`, reload)}>
                                {item.active ? "Stop using" : "Use"}
                              </button>
                            )}
                          </>
                        ),
                      },
                    ] satisfies DataTableColumn<Indicator>[]
                  }
                />
              )}
              <Pager total={page.total} limit={PAGE_SIZE} offset={filters.offset} what={words.noun} onOffset={(value) => filters.set("offset", value ? String(value) : null)} />
            </Card>
            <p className="muted">A match is a hint for the analyst. It changes neither the risk score nor the state of an incident.</p>
          </>
        )}
      </Loaded>
      {dialog === "add" && (
        <Dialog title={words.add} onClose={() => setDialog(null)}>
          <AddForm purpose={purpose} kinds={kinds} busy={busy} onAdd={(body) => void run(addIndicator(body), (made) => `${made.value} is stored${made.sightings ? ` and was seen in ${counted(made.sightings, "event")}` : ""}.`, () => { setDialog(null); reload(); })}>
            <NoticeLine notice={notice} />
          </AddForm>
        </Dialog>
      )}
      {dialog === "import" && (
        <ImportDialog
          title="Import indicators"
          help={<p>One value per line, or a CSV file with the columns <code>value</code>, <code>kind</code>, <code>severity</code> and <code>note</code>. Only <code>value</code> is needed.</p>}
          send={importIndicators}
          summary={(answer) => `${answer.created} new, ${answer.known} already known.`}
          onClose={() => setDialog(null)}
          onDone={() => {
            setDialog(null);
            reload();
          }}
        />
      )}
    </section>
  );
}

function AddForm({ purpose, kinds, busy, onAdd, children }: { purpose: Purpose; kinds: Indicator["kind"][]; busy: boolean; onAdd: (body: IndicatorInput) => void; children: React.ReactNode }) {
  return (
    <form
      className="stack"
      onSubmit={(event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        const text = formText(event.currentTarget);
        onAdd({
          purpose,
          kind: text("kind") as Indicator["kind"],
          value: text("value"),
          severity: text("severity") as Severity,
          source: text("source"),
          note: text("note") || null,
          valid_until: text("until") ? new Date(`${text("until")}T23:59:59`).toISOString() : null,
        });
      }}
    >
      {children}
      <label className="field">Kind<select name="kind">{kinds.map((key) => <option key={key} value={key}>{KIND_LABELS[key]}</option>)}</select></label>
      <label className="field">Value<input name="value" className="mono" maxLength={512} required /></label>
      <label className="field">
        Severity
        <select name="severity" defaultValue={purpose === "decoy" ? "critical" : "high"}>{(Object.keys(SEVERITY_LABELS) as Severity[]).map((key) => <option key={key} value={key}>{SEVERITY_LABELS[key]}</option>)}</select>
      </label>
      <label className="field">Where it comes from<input name="source" maxLength={120} defaultValue={purpose === "decoy" ? "Our own decoy" : ""} required /></label>
      <label className="field">Valid until (optional)<input name="until" type="date" /></label>
      <label className="field">Note (optional)<textarea name="note" rows={2} maxLength={2000} /></label>
      <button type="submit" className="button--primary" disabled={busy}>Save</button>
    </form>
  );
}
