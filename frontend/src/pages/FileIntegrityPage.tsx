import type { FileChange } from "../api/c1";
import { listFileChanges } from "../api/console";
import { DataTable, type DataTableColumn } from "../components/DataTable";
import { SearchFilter } from "../components/Filters";
import { IconFileCheck } from "../components/icons";
import { Badge, Empty, Loaded, PageHeader, Stat, StatRow } from "../components/Page";
import { Pager } from "../components/Pager";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

const PAGE_SIZE = 50;

export function FileIntegrityPage() {
  const { hours, label } = useTimeWindow();
  const filters = useUrlFilters();
  const query = { hours, q: filters.get("q"), limit: PAGE_SIZE, offset: filters.offset };
  const { load, reload } = useLoad((signal) => listFileChanges(query, signal), "the file changes", JSON.stringify(query));
  return (
    <section>
      <PageHeader title={PAGE_LABELS.fileIntegrity}>Files that were added, changed or deleted, as the Wazuh agents reported them. ICD has no agent of its own. {label}.</PageHeader>
      <Loaded load={load} reload={reload} what="the file changes">
        {(page) => (
          <>
            <StatRow>
              <Stat label="Changes" value={page.total} tone="accent" />
              {(["added", "modified", "deleted"] as const).map((key) => <Stat key={key} label={key[0]!.toUpperCase() + key.slice(1)} value={page.by_change[key] ?? 0} />)}
            </StatRow>
            <div className="toolbar"><SearchFilter name="Find file changes" label="Path or host" value={query.q} onSearch={(text) => filters.set("q", text)} /></div>
            {page.items.length === 0 ? (
              <Empty title={query.q ? "No change matches" : "No file change was reported"} icon={<IconFileCheck />}>Switch on file integrity monitoring (syscheck) in Wazuh and send its alerts to ICD. Without that, this page stays empty even when files change.</Empty>
            ) : (
              <DataTable
                caption="File changes"
                rows={page.items}
                rowKey={(item) => `${item.upload_id}|${item.event_id}`}
                columns={
                  [
                    { key: "time", header: "Time", renderCell: (item) => <span className="mono nowrap">{formatLocalDateTime(item.timestamp)}</span> },
                    { key: "path", header: "File", rowHeader: true, renderCell: (item) => <><span className="mono break">{item.path}</span>{item.sha256 && <span className="cell-note mono" title={item.sha256}>SHA-256 {item.sha256.slice(0, 16)}…</span>}</> },
                    { key: "change", header: "Change", renderCell: (item) => <Badge tone={item.change === "deleted" ? "bad" : item.change === "added" ? "accent" : "warn"}>{item.change ?? "Not stated"}</Badge> },
                    { key: "host", header: "Host", renderCell: (item) => <span className="mono">{item.host ?? "—"}</span> },
                    { key: "by", header: "File owner", renderCell: (item) => <span className="mono">{item.changed_by ?? "—"}</span> },
                    { key: "flag", header: "Alert", renderCell: (item) => (item.suspicious ? <Badge tone="high">Suspicious</Badge> : "—") },
                  ] satisfies DataTableColumn<FileChange>[]
                }
              />
            )}
            <Pager total={page.total} limit={PAGE_SIZE} offset={filters.offset} what="changes" onOffset={(value) => filters.set("offset", value ? String(value) : null)} />
          </>
        )}
      </Loaded>
    </section>
  );
}
