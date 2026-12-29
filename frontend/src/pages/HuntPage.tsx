import { useState } from "react";
import { Link } from "react-router";
import type { EventFacets, FoundEvent } from "../api/c1";
import { getFacets, searchEvents } from "../api/console";
import { counted } from "../components/count";
import { DataTable } from "../components/DataTable";
import { SelectFilter } from "../components/Filters";
import { IconSearch } from "../components/icons";
import { Badge, Card, Empty, Loaded, PageHeader } from "../components/Page";
import { Pager } from "../components/Pager";
import { SavedViews } from "../components/SavedViews";
import { formatLocalDateTime } from "../countdown/clock";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { DATASET_LABELS, ENTITY_LABELS, PAGE_LABELS } from "../labels";
import type { DatasetSource } from "../api/c1";
import { useTimeWindow } from "../shell/timeWindow";

const PAGE_SIZE = 50;
const SOURCES = Object.keys(DATASET_LABELS) as DatasetSource[];

/** Ready questions. Each is only text for the search box, so everybody can read and change it. */
const QUESTIONS = [
  ["Failed sign-ins as root", "type:logon_failure user:root", "Attempts on the most powerful account"],
  ["Everything a rule found suspicious", "suspicious:yes", "Every event behind an alert"],
  ["Use of sudo", '"sudo"', "Commands run with raised rights"],
  ["Not found suspicious, from outside", "suspicious:no -src_ip:10.0.0.0/8 -src_ip:192.168.0.0/16 -src_ip:172.16.0.0/12", "What no rule reported"],
  ["Remote desktop and SSH", "port:3389", "Change the port to 22 for SSH"],
] as const;
/** The facet's name in the answer and the field of the query that filters by it. */
const FACET_FIELDS: Record<string, string> = { host: "host", user: "user", src_ip: "src_ip", dst_ip: "dst_ip", event_type: "type", dataset_id: "source" };
const FACET_LABELS: Record<string, string> = { ...ENTITY_LABELS, event_type: "Kind of event", dataset_id: "Log source" };

const quoted = (value: string) => (/[\s"]/.test(value) ? `"${value.replaceAll('"', "")}"` : value);

export function HuntPage() {
  const { hours, label } = useTimeWindow();
  const filters = useUrlFilters();
  const q = filters.get("q");
  const source = oneOf(filters.get("source"), SOURCES);
  const asked = filters.params.has("q");
  const [open, setOpen] = useState<FoundEvent | null>(null);
  const query = { q, dataset_id: source, hours };
  const search = (text: string) => {
    setOpen(null);
    const next = new URLSearchParams(filters.params);
    next.set("q", text);
    next.delete("offset");
    filters.replace(next);
  };
  const add = (field: string, value: string, minus = false) => search(`${q} ${minus ? "-" : ""}${field}:${quoted(value)}`.trim());

  return (
    <section>
      <PageHeader title={PAGE_LABELS.hunt}>Search every stored event, also the ones that no rule reported. {label}.</PageHeader>
      <form
        className="hunt-bar"
        role="search"
        aria-label="Search events"
        onSubmit={(event) => {
          event.preventDefault();
          search(String(new FormData(event.currentTarget).get("q") ?? "").trim());
        }}
      >
        <IconSearch />
        <input key={q} name="q" type="search" className="mono" defaultValue={q} maxLength={1000} aria-label="Query" placeholder='user:root src_ip:203.0.113.0/24 -host:web-01 "failed password"' />
        <button type="submit" className="button--primary">Search</button>
      </form>
      <details className="hunt-help">
        <summary>How to write a query</summary>
        <p>
          Every condition must hold. Fields: <code>host</code>, <code>user</code>, <code>src_ip</code>, <code>dst_ip</code>, <code>ip</code>,{" "}
          <code>port</code>, <code>type</code>, <code>source</code>, <code>suspicious</code>. An address may be a network, a host or
          account may hold <code>*</code>, a minus excludes, and quotes keep words together. Text without a field is looked for in the
          event itself.
        </p>
      </details>
      <div className="toolbar">
        <SelectFilter label="Log source" value={source ?? ""} options={SOURCES.map((key) => [key, DATASET_LABELS[key]] as const)} onChange={(value) => filters.set("source", value)} />
        <SavedViews page="hunt" query={filters.query} onOpen={filters.open} />
      </div>
      {asked ? (
        <Results query={query} offset={filters.offset} onOffset={(value) => filters.set("offset", value ? String(value) : null)} onAdd={add} open={open} onOpen={setOpen} />
      ) : (
        <Card title="Start with a question">
          <ul className="question-list">
            {QUESTIONS.map(([title, text, note]) => (
              <li key={title}>
                <button type="button" onClick={() => search(text)}>
                  <strong>{title}</strong>
                  <span>{note}</span>
                  <code>{text}</code>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </section>
  );
}

function Results({ query, offset, onOffset, onAdd, open, onOpen }: {
  query: { q: string; dataset_id: DatasetSource | null; hours: number | null };
  offset: number;
  onOffset: (offset: number) => void;
  onAdd: (field: string, value: string, minus?: boolean) => void;
  open: FoundEvent | null;
  onOpen: (event: FoundEvent | null) => void;
}) {
  const key = JSON.stringify(query);
  const events = useLoad((signal) => searchEvents({ ...query, limit: PAGE_SIZE, offset }, signal), "the events", `${key}|${offset}`);
  const facets = useLoad((signal) => getFacets(query, signal), "what they have in common", key);
  return (
    <div className="hunt">
      <aside className="hunt__facets" aria-label="What the events have in common">
        <Loaded load={facets.load} reload={facets.reload} what="the values">
          {(data) => <Facets facets={data} onAdd={onAdd} />}
        </Loaded>
      </aside>
      <div className="hunt__results">
        <Loaded load={events.load} reload={events.reload} what="the events">
          {(page) =>
            page.total === 0 ? (
              <Empty title="No event matches">Nothing in the stored logs fits this query and time range. That does not prove that it never happened: ICD only knows the logs it received.</Empty>
            ) : (
              <>
                <p className="muted" role="status">
                  {page.capped ? `More than ${page.total} events` : counted(page.total, "event")}. Reading them is recorded in the audit log.
                </p>
                <DataTable
                  caption="Events"
                  className="event-table"
                  rows={page.items}
                  rowKey={(item) => `${item.upload_id}|${item.event.event_id}`}
                  onRowActivate={onOpen}
                  rowLabel={(item) => `Event ${item.event.event_id}`}
                  columns={[
                    { key: "time", header: "Time", renderCell: ({ event }) => <span className="mono nowrap">{formatLocalDateTime(event.timestamp)}</span> },
                    { key: "type", header: "Kind", renderCell: ({ event, suspicious }) => <>{event.event_type} {suspicious && <Badge tone="high">Suspicious</Badge>}</> },
                    { key: "host", header: "Host", renderCell: ({ event }) => <span className="mono">{event.host ?? "—"}</span> },
                    { key: "user", header: "Account", renderCell: ({ event }) => <span className="mono">{event.user ?? "—"}</span> },
                    { key: "src", header: "Source", renderCell: ({ event }) => <span className="mono">{event.src_ip ?? "—"}</span> },
                    { key: "summary", header: "Event", rowHeader: true, renderCell: ({ event }) => <span className="event-table__text">{event.summary}</span> },
                  ]}
                />
                <Pager total={page.total} limit={PAGE_SIZE} offset={offset} what="events" onOffset={onOffset} />
              </>
            )
          }
        </Loaded>
      </div>
      {open && <EventPanel found={open} onClose={() => onOpen(null)} onAdd={onAdd} />}
    </div>
  );
}

function Facets({ facets, onAdd }: { facets: EventFacets; onAdd: (field: string, value: string, minus?: boolean) => void }) {
  return (
    <>
      {facets.capped && <p className="card__note">Counted over the newest {facets.total} events.</p>}
      {Object.entries(facets.fields).map(([name, values]) =>
        values && values.length > 0 ? (
          <section key={name} className="facet" aria-label={FACET_LABELS[name] ?? name}>
            <h2>{FACET_LABELS[name] ?? name}</h2>
            <ul>
              {values.map(({ value, count }) => (
                <li key={value}>
                  <button type="button" onClick={() => onAdd(FACET_FIELDS[name] ?? name, value)} title={`Only ${value}`}>
                    <span className="mono">{value}</span>
                    <span className="num">{count}</span>
                  </button>
                  <button type="button" className="facet__minus" aria-label={`Leave out ${value}`} onClick={() => onAdd(FACET_FIELDS[name] ?? name, value, true)}>
                    −
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ) : null,
      )}
    </>
  );
}

function EventPanel({ found, onClose, onAdd }: { found: FoundEvent; onClose: () => void; onAdd: (field: string, value: string) => void }) {
  const { event } = found;
  const entities = (["host", "user", "src_ip", "dst_ip"] as const).filter((field) => event[field]);
  const extra = Object.entries(event.extra_fields ?? {}).filter(([, value]) => value !== null && value !== undefined);
  return (
    <aside className="side-panel" aria-label="Event">
      <header className="side-panel__head">
        <h2>{event.event_type}</h2>
        <button type="button" className="button--quiet" onClick={onClose}>Close</button>
      </header>
      <p>{event.summary}</p>
      <p className="mono muted">{formatLocalDateTime(event.timestamp)}</p>
      {found.incident_ids.length > 0 ? (
        <p>
          In{" "}
          {found.incident_ids.map((id, index) => (
            <span key={id}>{index > 0 && ", "}<Link className="mono" to={`/incidents/${encodeURIComponent(id)}#event-${encodeURIComponent(event.event_id)}`}>{id}</Link></span>
          ))}
        </p>
      ) : (
        <p className="muted">In no incident.</p>
      )}
      <h3>Search for the same</h3>
      <ul className="facts-list">
        {entities.map((field) => (
          <li key={field}>
            {ENTITY_LABELS[field]}{" "}
            <button type="button" className="link-button mono" onClick={() => onAdd(field, String(event[field]))}>{event[field]}</button>
          </li>
        ))}
      </ul>
      {(event.detections ?? []).length > 0 && (
        <>
          <h3>Detected by</h3>
          <ul className="plain-list">{event.detections?.map((item) => <li key={item.rule_id}>{item.title}</li>)}</ul>
        </>
      )}
      <h3>Fields of the source</h3>
      <dl className="facts">
        {event.src_port != null && <><dt>Source port</dt><dd>{event.src_port}</dd></>}
        {event.dst_port != null && <><dt>Destination port</dt><dd>{event.dst_port}</dd></>}
        {extra.map(([name, value]) => (
          <div key={name} className="facts__row"><dt>{name}</dt><dd className="mono">{String(value)}</dd></div>
        ))}
        <dt>Event ID</dt>
        <dd className="mono">{event.event_id}</dd>
        <dt>Record</dt>
        <dd className="mono">{event.provenance.source_file}, {event.provenance.record_ref}</dd>
      </dl>
    </aside>
  );
}
