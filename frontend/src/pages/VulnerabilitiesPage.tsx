import { useState } from "react";
import type { Severity, Vulnerability } from "../api/c1";
import { addVulnerability, changeVulnerability, importVulnerabilities, listVulnerabilities } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { AlertSeverity } from "../components/AlertChips";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter, SelectFilter } from "../components/Filters";
import { IconWeakness } from "../components/icons";
import { ImportDialog } from "../components/ImportDialog";
import { Badge, Chips, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow, type Tone } from "../components/Page";
import { Pager } from "../components/Pager";
import { formatLocalDateTime } from "../countdown/clock";
import { formText, useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS, SEVERITY_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";

const PAGE_SIZE = 50;
const SEVERITIES = Object.keys(SEVERITY_LABELS) as Severity[];
const STATES: Record<Vulnerability["status"], [string, Tone]> = { open: ["Open", "bad"], accepted: ["Accepted", "warn"], fixed: ["Fixed", "ok"] };
const STATE_KEYS = Object.keys(STATES) as Vulnerability["status"][];

/** Weaknesses that a scanner or a person reported. ICD scans nothing itself. */
export function VulnerabilitiesPage() {
  const mayWrite = can(useCurrentUser(), "assets.write");
  const filters = useUrlFilters();
  const severity = oneOf(filters.get("severity"), SEVERITIES);
  const status = filters.get("status") === "all" ? null : (oneOf(filters.get("status"), STATE_KEYS) ?? "open");
  const query = { severity, status, q: filters.get("q"), limit: PAGE_SIZE, offset: filters.offset };
  const { load, reload } = useLoad((signal) => listVulnerabilities(query, signal), "the vulnerabilities", JSON.stringify(query));
  const { busy, notice, run } = useAction();
  const [dialog, setDialog] = useState<"add" | "import" | Vulnerability | null>(null);
  const done = () => {
    setDialog(null);
    reload();
  };
  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.vulnerabilities}
        actions={
          mayWrite && (
            <>
              <button type="button" onClick={() => setDialog("import")}>Import a scan</button>
              <button type="button" className="button--primary" onClick={() => setDialog("add")}>Add one</button>
            </>
          )
        }
      >
        Known weaknesses of your registered assets, as your scanner or a person reported them. ICD does not scan and does not change the risk score with them.
      </PageHeader>
      <NoticeLine notice={dialog ? null : notice} />
      <Loaded load={load} reload={reload} what="the vulnerabilities">
        {(page) => (
          <>
            <StatRow>
              {(["critical", "high", "medium", "low"] as const).map((key) => (
                <Stat key={key} label={`Open, ${SEVERITY_LABELS[key].toLowerCase()}`} value={page.open_by_severity[key] ?? 0} tone={({ critical: "bad", high: "high", medium: "warn", low: "accent" } as const)[key]} />
              ))}
              <Stat label="Important assets" value={page.open_critical_assets} note="Tier 1 or 2 with an open serious one" tone="bad" />
            </StatRow>
            <div className="toolbar">
              <SearchFilter name="Find vulnerabilities" label="CVE, title or asset" value={filters.get("q")} onSearch={(text) => filters.set("q", text)} />
              <SelectFilter label="State" value={status === "open" ? "" : (status ?? "all")} all="Open" options={[["accepted", "Accepted"], ["fixed", "Fixed"], ["all", "Every state"]]} onChange={(value) => filters.set("status", value)} />
            </div>
            <Chips label="Severity" value={severity ?? ""} options={[["", "All severities"], ...SEVERITIES.map((key) => [key, SEVERITY_LABELS[key]] as const)]} onChange={(value) => filters.set("severity", value)} />
            {page.items.length === 0 ? (
              <Empty title={severity || query.q || status !== "open" ? "Nothing matches these filters" : "No open vulnerability is recorded"} icon={<IconWeakness />}>
                This is not a statement that your systems have none. Import the result of a scan to fill the list.
              </Empty>
            ) : (
              <DataTable
                caption="Vulnerabilities"
                rows={page.items}
                rowKey={(item) => String(item.vulnerability_id)}
                columns={
                  [
                    { key: "cve", header: "Weakness", rowHeader: true, renderCell: (item) => <><span className="mono">{item.cve}</span><span className="cell-note">{item.title}</span></> },
                    { key: "severity", header: "Severity", renderCell: (item) => <><AlertSeverity severity={item.severity} />{item.cvss !== null && <span className="cell-note">CVSS {item.cvss.toFixed(1)}</span>}</> },
                    { key: "asset", header: "Asset", renderCell: (item) => <><span className="mono">{item.asset_id}</span><span className="cell-note">Tier {item.criticality_tier}</span></> },
                    { key: "found", header: "Found", renderCell: (item) => <>{item.found_on}<span className="cell-note">{item.source}</span></> },
                    { key: "state", header: "State", renderCell: (item) => <><Badge tone={STATES[item.status][1]}>{STATES[item.status][0]}</Badge>{item.note && <span className="cell-note">{item.note} ({item.updated_by}, {formatLocalDateTime(item.updated_at).slice(0, 10)})</span>}</> },
                    ...(mayWrite ? [{ key: "change", header: "Action", renderCell: (item: Vulnerability) => <button type="button" aria-label={`Change ${item.cve} on ${item.asset_id}`} onClick={() => setDialog(item)}>Change</button> }] : []),
                  ] satisfies DataTableColumn<Vulnerability>[]
                }
              />
            )}
            <Pager total={page.total} limit={PAGE_SIZE} offset={filters.offset} what="vulnerabilities" onOffset={(value) => filters.set("offset", value ? String(value) : null)} />
          </>
        )}
      </Loaded>
      {dialog === "import" && (
        <ImportDialog
          title="Import a scan"
          help={<p>A CSV file with the columns <code>asset</code>, <code>cve</code>, <code>title</code>, <code>severity</code> and <code>cvss</code>. The asset is its ID, host name or fixed address in the register.</p>}
          send={importVulnerabilities}
          summary={(answer) => `${answer.created} new, ${answer.updated} updated, ${answer.unchanged} unchanged.`}
          onClose={() => setDialog(null)}
          onDone={done}
        />
      )}
      {dialog === "add" && (
        <Dialog title="Add a vulnerability" onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(
                addVulnerability({ asset_id: text("asset"), cve: text("cve"), title: text("title"), severity: text("severity") as Severity, cvss: text("cvss") ? Number(text("cvss")) : null, source: text("source") }),
                `${text("cve")} is recorded.`,
                done,
              );
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">Asset ID<input name="asset" className="mono" required maxLength={128} /></label>
            <label className="field">CVE<input name="cve" className="mono" required placeholder="CVE-2026-12345" /></label>
            <label className="field">Title<input name="title" required maxLength={300} /></label>
            <label className="field">Severity<select name="severity" defaultValue="high">{SEVERITIES.map((key) => <option key={key} value={key}>{SEVERITY_LABELS[key]}</option>)}</select></label>
            <label className="field">CVSS (optional)<input name="cvss" type="number" min={0} max={10} step={0.1} /></label>
            <label className="field">Reported by<input name="source" required maxLength={120} placeholder="Name of the scan or person" /></label>
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === "object" && (
        <Dialog title={`${dialog.cve} on ${dialog.asset_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(changeVulnerability(dialog.vulnerability_id, { status: text("status") as Vulnerability["status"], note: text("note") || null }), "Saved.", done);
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">State<select name="status" defaultValue={dialog.status}>{STATE_KEYS.map((key) => <option key={key} value={key}>{STATES[key][0]}</option>)}</select></label>
            <label className="field">Note (needed to accept the risk)<textarea name="note" rows={2} maxLength={2000} defaultValue={dialog.note ?? ""} /></label>
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
    </section>
  );
}
