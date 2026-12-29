import type { Control } from "../api/c1";
import { getCompliance } from "../api/console";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { Badge, Loaded, PageHeader, Stat, StatRow, type Tone } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { PAGE_LABELS } from "../labels";

const STATE: Record<Control["state"], [Tone, string]> = { ok: ["ok", "Holds"], attention: ["warn", "Needs attention"], unknown: ["quiet", "ICD cannot tell"] };

export function CompliancePage() {
  const { load, reload } = useLoad(getCompliance, "the checks");
  return (
    <section>
      <PageHeader title={PAGE_LABELS.compliance} actions={<><button type="button" onClick={reload}>Check again</button><button type="button" className="button--primary" onClick={() => window.print()}>Print or save as PDF</button></>}>
        What ICD can prove about itself, next to the controls of ISO/IEC 27001:2022 and NIST CSF 2.0 that it helps with. It is evidence for an audit, not a certificate.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the checks">
        {({ controls, checked_at }) => (
          <>
            <StatRow>
              {(Object.keys(STATE) as Control["state"][]).map((key) => <Stat key={key} label={STATE[key][1]} value={controls.filter((item) => item.state === key).length} tone={STATE[key][0]} />)}
            </StatRow>
            <DataTable
              caption="Checks"
              rows={controls}
              rowKey={(item) => item.key}
              columns={
                [
                  { key: "title", header: "Check", rowHeader: true, renderCell: (item) => <>{item.title}<span className="cell-note">{item.finding}</span></> },
                  { key: "state", header: "Result", renderCell: (item) => <Badge tone={STATE[item.state][0]}>{STATE[item.state][1]}</Badge> },
                  { key: "iso", header: "ISO/IEC 27001 Annex A", renderCell: (item) => item.iso_27001.join(", ") },
                  { key: "nist", header: "NIST CSF 2.0", renderCell: (item) => item.nist_csf.join(", ") },
                ] satisfies DataTableColumn<Control>[]
              }
            />
            <p className="muted">Checked {formatLocalDateTime(checked_at)}. Your organisation needs many controls that no software can check.</p>
          </>
        )}
      </Loaded>
    </section>
  );
}
