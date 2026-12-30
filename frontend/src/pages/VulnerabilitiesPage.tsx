import { useState } from "react";
import type { Severity, Vulnerability, VulnerabilityPage } from "../api/c1";
import type { Level } from "../api/contracts";
import { addRisk, addVulnerability, changeVulnerability, importVulnerabilities, listVulnerabilities, verifyVulnerability } from "../api/console";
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
import { ratings } from "../incidents/weakness";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS, SEVERITY_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";
import { LEVEL_LABELS } from "./impact";

const PAGE_SIZE = 50;
const SEVERITIES = Object.keys(SEVERITY_LABELS) as Severity[];
const STATES: Record<Vulnerability["status"], [string, Tone]> = { open: ["Open", "bad"], accepted: ["Accepted", "warn"], fixed: ["Fixed", "ok"] };
const STATE_KEYS = Object.keys(STATES) as Vulnerability["status"][];

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD

/** Weaknesses that a scanner or a person reported. ICD scans nothing itself. */
export function VulnerabilitiesPage() {
  const user = useCurrentUser();
  const mayWrite = can(user, "assets.write");
  const mayRegister = can(user, "risks.write");
  const filters = useUrlFilters();
  const severity = oneOf(filters.get("severity"), SEVERITIES);
  const status = filters.get("status") === "all" ? null : (oneOf(filters.get("status"), STATE_KEYS) ?? "open");
  const query = { severity, status, verified: oneOf(filters.get("verified"), ["true", "false"] as const), q: filters.get("q"), limit: PAGE_SIZE, offset: filters.offset };
  const { load, reload } = useLoad((signal) => listVulnerabilities(query, signal), "the vulnerabilities", JSON.stringify(query));
  const { busy, notice, run } = useAction();
  const [dialog, setDialog] = useState<"add" | "import" | { change: Vulnerability } | { register: Vulnerability } | { verify: Vulnerability; options: VulnerabilityPage["attack_options"] } | null>(null);
  const verified = oneOf(filters.get("verified"), ["true", "false"] as const);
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
        Known weaknesses of your registered assets, as your scanner or a person reported them. ICD does not scan. Only a weakness that a person verified, and that an attack uses, raises the risk of an incident. CVSS and EPSS are information.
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
              <SelectFilter label="Check" value={verified ?? ""} all="Verified or not" options={[["true", "Verified"], ["false", "Not verified"]]} onChange={(value) => filters.set("verified", value)} />
            </div>
            <Chips label="Severity" value={severity ?? ""} options={[["", "All severities"], ...SEVERITIES.map((key) => [key, SEVERITY_LABELS[key]] as const)]} onChange={(value) => filters.set("severity", value)} />
            {page.items.length === 0 ? (
              <Empty title={severity || query.q || verified || status !== "open" ? "Nothing matches these filters" : "No open vulnerability is recorded"} icon={<IconWeakness />}>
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
                    { key: "severity", header: "Severity", renderCell: (item) => <><AlertSeverity severity={item.severity} />{(item.cvss !== null || item.epss !== null) && <span className="cell-note">{ratings(item)}</span>}</> },
                    { key: "asset", header: "Asset", renderCell: (item) => <><span className="mono">{item.asset_id}</span><span className="cell-note">Tier {item.criticality_tier}</span></> },
                    { key: "found", header: "Found", renderCell: (item) => <>{item.found_on}<span className="cell-note">{item.source}</span></> },
                    { key: "check", header: "Check", renderCell: (item) => (item.verified_by ? <><Badge tone="ok">Verified</Badge><span className="cell-note">{item.evidence} ({item.verified_by})</span><span className="cell-note">Used by: {item.attacks.map((attack) => page.attack_options.find((one) => one.id === attack)?.title ?? attack).join(", ") || (item.cve.startsWith("CVE") ? "an alert that names this CVE" : "no attack chosen, so it changes no risk")}</span></> : <Badge tone="warn">Not verified</Badge>) },
                    { key: "state", header: "State", renderCell: (item) => <><Badge tone={STATES[item.status][1]}>{STATES[item.status][0]}</Badge>{item.fixed_on && <span className="cell-note">Repaired {item.fixed_on}</span>}{item.note && <span className="cell-note">{item.note} ({item.updated_by}, {formatLocalDateTime(item.updated_at).slice(0, 10)})</span>}</> },
                    ...(mayWrite || mayRegister ? [{ key: "change", header: "Action", renderCell: (item: Vulnerability) => <>{mayWrite && <><button type="button" aria-label={`Check ${item.cve} on ${item.asset_id}`} onClick={() => setDialog({ verify: item, options: page.attack_options })}>{item.verified_by ? "Edit check" : "Verify"}</button> <button type="button" aria-label={`Change ${item.cve} on ${item.asset_id}`} onClick={() => setDialog({ change: item })}>Change state</button></>} {mayRegister && item.status === "open" && <button type="button" aria-label={`Put ${item.cve} on ${item.asset_id} on the risk register`} onClick={() => setDialog({ register: item })}>Risk register</button>}</> }] : []),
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
          help={<p>A CSV file with the columns <code>asset</code>, <code>cve</code>, <code>title</code>, <code>severity</code> and <code>cvss</code>. The asset is its ID, host name or fixed address in the register. Optional: <code>epss</code>, and <code>verified</code> (yes) with <code>evidence</code> and <code>attacks</code>.</p>}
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
                addVulnerability({ asset_id: text("asset"), cve: text("cve"), title: text("title"), severity: text("severity") as Severity, cvss: text("cvss") ? Number(text("cvss")) : null, epss: text("epss") ? Number(text("epss")) : null, source: text("source") }),
                `${text("cve")} is recorded.`,
                done,
              );
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">Asset ID<input name="asset" className="mono" required maxLength={128} /></label>
            <label className="field">CVE, or CWE for your own code<input name="cve" className="mono" required placeholder="CVE-2026-12345 or CWE-89" /></label>
            <label className="field">Title<input name="title" required maxLength={300} /></label>
            <label className="field">Severity<select name="severity" defaultValue="high">{SEVERITIES.map((key) => <option key={key} value={key}>{SEVERITY_LABELS[key]}</option>)}</select></label>
            <label className="field">CVSS (optional)<input name="cvss" type="number" min={0} max={10} step={0.1} /></label>
            <label className="field">EPSS, 0 to 1 (optional)<input name="epss" type="number" min={0} max={1} step="any" /></label>
            <label className="field">Reported by<input name="source" required maxLength={120} placeholder="Name of the scan or person" /></label>
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === "object" && "verify" in dialog && (
        <Dialog title={`Check of ${dialog.verify.cve} on ${dialog.verify.asset_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              const evidence = String(data.get("evidence") ?? "").trim();
              void run(verifyVulnerability(dialog.verify.vulnerability_id, { verified: true, evidence, attacks: data.getAll("attacks").map(String) }), `${dialog.verify.cve} is verified. The undecided incidents of the asset were rated again.`, done);
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">How was it checked?<textarea name="evidence" rows={2} maxLength={2000} required defaultValue={dialog.verify.evidence ?? ""} /></label>
            <label className="field">Attacks that use it<select name="attacks" multiple size={8} defaultValue={dialog.verify.attacks}>{dialog.options.map((one) => <option key={one.id} value={one.id}>{one.title}</option>)}</select></label>
            <p className="muted">Hold Ctrl to choose more than one.{dialog.verify.cve.startsWith("CVE") && ` An alert of another tool that names ${dialog.verify.cve} is found without a choice.`}</p>
            <button type="submit" className="button--primary" disabled={busy}>Save as verified</button>
            {dialog.verify.verified_by && <button type="button" disabled={busy} onClick={() => void run(verifyVulnerability(dialog.verify.vulnerability_id, { verified: false }), `${dialog.verify.cve} is no longer verified.`, done)}>Take the check back</button>}
          </form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === "object" && "change" in dialog && (
        <Dialog title={`${dialog.change.cve} on ${dialog.change.asset_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(changeVulnerability(dialog.change.vulnerability_id, { status: text("status") as Vulnerability["status"], note: text("note") || null, fixed_on: text("status") === "fixed" ? text("fixed_on") || null : null }), "Saved.", done);
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">State<select name="status" defaultValue={dialog.change.status}>{STATE_KEYS.filter((key) => key !== "accepted" || dialog.change.status === "accepted").map((key) => <option key={key} value={key}>{STATES[key][0]}</option>)}</select></label>
            <p className="muted">To accept a weakness, put it on the risk register. A second person signs it there.</p>
            <label className="field">Note<textarea name="note" rows={2} maxLength={2000} defaultValue={dialog.change.note ?? ""} /></label>
            <label className="field">Day of the repair (only if fixed)<input name="fixed_on" type="date" max={today()} defaultValue={dialog.change.fixed_on ?? ""} /></label>
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
      {dialog !== null && typeof dialog === "object" && "register" in dialog && (
        <Dialog title={`Risk of ${dialog.register.cve} on ${dialog.register.asset_id}`} onClose={() => setDialog(null)}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const text = formText(event.currentTarget);
              void run(addRisk({ vulnerability_id: dialog.register.vulnerability_id, likelihood: text("likelihood") as Level, description: text("description") }), (risk) => `It is R-${risk.risk_id} on the risk register: ${LEVEL_LABELS[risk.level]} risk.`, done);
            }}
          >
            <NoticeLine notice={notice} />
            <label className="field">How likely is it that an attack uses it and does harm?<select name="likelihood" required defaultValue="">{[<option key="" value="" disabled>Choose</option>, ...(Object.keys(LEVEL_LABELS) as Level[]).map((key) => <option key={key} value={key}>{LEVEL_LABELS[key]}</option>)]}</select></label>
            <label className="field">What could happen, and why so likely?<textarea name="description" rows={3} maxLength={2000} required /></label>
            <p className="muted">{ratings(dialog.register) && `For your judgement: ${ratings(dialog.register)}. `}The impact comes from the asset register, and NIST Table I-2 gives the risk.</p>
            <button type="submit" className="button--primary" disabled={busy}>Save</button>
          </form>
        </Dialog>
      )}
    </section>
  );
}
