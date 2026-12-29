import { useMemo, useState } from "react";
import { Link } from "react-router";
import type { AttackGraph } from "../api/c1";
import { getGraph } from "../api/console";
import { counted } from "../components/count";
import { IconEntities } from "../components/icons";
import { Card, Empty, Loaded, PageHeader } from "../components/Page";
import { useLoad } from "../hooks/useLoad";
import { useUrlFilters } from "../hooks/useUrlFilters";
import { ENTITY_LABELS, INCIDENT_STATUS_LABELS, PAGE_LABELS, RISK_LEVEL_LABELS } from "../labels";
import { useTimeWindow } from "../shell/timeWindow";

const WIDTH = 1080;
const NODE_W = 230;
const NODE_H = 38;
const ROW = 50;
const COLUMNS = [8, (WIDTH - NODE_W) / 2, WIDTH - NODE_W - 8] as const;
/** Who acts stands left, what is hit stands right, the incidents that connect them in the middle. */
const COLUMN_OF = { src_ip: 0, user: 0, host: 2, dst_ip: 2 } as const;

type Node = { id: string; column: 0 | 1 | 2; y: number; title: string; note: string; tone: string };

function place(graph: AttackGraph): Map<string, Node> {
  const columns: Omit<Node, "y">[][] = [[], [], []];
  for (const entity of graph.entities) {
    columns[COLUMN_OF[entity.kind]]!.push({
      id: `${entity.kind}:${entity.value}`,
      column: COLUMN_OF[entity.kind],
      title: entity.value,
      note: `${ENTITY_LABELS[entity.kind]}, ${entity.incidents} ${entity.incidents === 1 ? "incident" : "incidents"}`,
      tone: entity.kind,
    });
  }
  for (const incident of graph.incidents) {
    columns[1]!.push({
      id: incident.incident_id,
      column: 1,
      title: incident.incident_type ?? "Not classified",
      note: `${incident.level ? `${RISK_LEVEL_LABELS[incident.level]} ${incident.score}` : "Not scored"}, ${INCIDENT_STATUS_LABELS[incident.status]}`,
      tone: `risk-${incident.level ?? "none"}`,
    });
  }
  const height = Math.max(...columns.map((column) => column.length)) * ROW;
  return new Map(
    columns.flatMap((column) =>
      column.map((node, index): [string, Node] => [node.id, { ...node, y: 8 + ((index + 0.5) * height) / column.length - NODE_H / 2 }]),
    ),
  );
}

export function AttackGraphPage() {
  const { hours, label } = useTimeWindow();
  const filters = useUrlFilters();
  const openOnly = filters.get("all") !== "yes";
  const { load, reload } = useLoad((signal) => getGraph({ hours, open_only: openOnly }, signal), "the graph", `${hours}|${openOnly}`);
  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.graph}
        actions={
          <label className="field--check">
            <input type="checkbox" checked={!openOnly} onChange={(event) => filters.set("all", event.target.checked ? "yes" : null)} /> Also finished incidents
          </label>
        }
      >
        Which addresses and accounts are behind which incidents, and what they reached. {label}. Only suspicious events draw a line.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the graph">
        {(graph) =>
          graph.incidents.length === 0 ? (
            <Empty title="No incident to draw" icon={<IconEntities />}>{openOnly ? "No open incident falls in this time range." : "No incident falls in this time range."}</Empty>
          ) : (
            <Graph graph={graph} />
          )
        }
      </Loaded>
    </section>
  );
}

function Graph({ graph }: { graph: AttackGraph }) {
  const nodes = useMemo(() => place(graph), [graph]);
  const [chosen, setChosen] = useState<string | null>(null);
  const links = graph.links.map((link) => ({ ...link, entity: `${link.kind}:${link.value}` }));
  // The chosen node, its direct neighbours, and for an address or host everything its incidents touch.
  const near = useMemo(() => {
    if (!chosen) return null;
    const found = new Set([chosen]);
    const incidents = new Set(graph.incidents.some((item) => item.incident_id === chosen) ? [chosen] : graph.links.filter((link) => `${link.kind}:${link.value}` === chosen).map((link) => link.incident_id));
    for (const link of graph.links) {
      if (!incidents.has(link.incident_id)) continue;
      found.add(link.incident_id);
      found.add(`${link.kind}:${link.value}`);
    }
    return found;
  }, [chosen, graph]);
  const height = Math.max(...[...nodes.values()].map((node) => node.y)) + NODE_H + 8;
  const chosenIncident = graph.incidents.find((item) => item.incident_id === chosen);
  const chosenNode = chosen ? nodes.get(chosen) : undefined;
  return (
    <>
      {graph.total > graph.incidents.length && <p className="note" role="note">Drawn: the {graph.incidents.length} riskiest of {graph.total} incidents.</p>}
      <div className="graph-layout">
        <div className="attack-graph">
          <svg viewBox={`0 0 ${WIDTH} ${height}`} role="group" aria-label={`Attack graph with ${graph.incidents.length} incidents and ${graph.entities.length} addresses, accounts and hosts`}>
            {links.map((link) => {
              const incident = nodes.get(link.incident_id);
              const entity = nodes.get(link.entity);
              if (!incident || !entity) return null;
              const left = entity.column === 0;
              const x1 = left ? COLUMNS[0] + NODE_W : COLUMNS[1] + NODE_W;
              const x2 = left ? COLUMNS[1] : COLUMNS[2];
              const [y1, y2] = (left ? [entity.y, incident.y] : [incident.y, entity.y]).map((y) => y + NODE_H / 2) as [number, number];
              const middle = (x1 + x2) / 2;
              const off = near && !(near.has(link.incident_id) && near.has(link.entity));
              return (
                <path
                  key={`${link.incident_id}|${link.entity}`}
                  className={off ? "attack-graph__link attack-graph__link--off" : "attack-graph__link"}
                  d={`M${x1} ${y1} C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`}
                  strokeWidth={1 + Math.min(4, Math.log10(link.events + 1) * 1.6)}
                >
                  <title>{`${link.value}: ${link.events} suspicious events in ${link.incident_id}`}</title>
                </path>
              );
            })}
            {[...nodes.values()].map((node) => (
              <g
                key={node.id}
                className={`attack-graph__node attack-graph__node--${node.tone}${near && !near.has(node.id) ? " attack-graph__node--off" : ""}`}
                role="button"
                tabIndex={0}
                aria-pressed={chosen === node.id}
                aria-label={`${node.title}, ${node.note}`}
                onClick={() => setChosen(chosen === node.id ? null : node.id)}
                onKeyDown={(event) => {
                  if (event.key !== "Enter" && event.key !== " ") return;
                  event.preventDefault();
                  setChosen(chosen === node.id ? null : node.id);
                }}
              >
                <rect x={COLUMNS[node.column]} y={node.y} width={NODE_W} height={NODE_H} rx="8" />
                <rect className="attack-graph__mark" x={COLUMNS[node.column]} y={node.y} width="4" height={NODE_H} rx="2" />
                <text x={COLUMNS[node.column] + 14} y={node.y + 16}>{node.title.length > 30 ? `${node.title.slice(0, 29)}…` : node.title}</text>
                <text className="attack-graph__note" x={COLUMNS[node.column] + 14} y={node.y + 30}>{node.note}</text>
              </g>
            ))}
          </svg>
        </div>
        {chosenNode && (
          <aside className="side-panel" aria-label="Chosen node">
            <header className="side-panel__head">
              <h2 className="break">{chosenNode.title}</h2>
              <button type="button" className="button--quiet" onClick={() => setChosen(null)}>Close</button>
            </header>
            <p className="muted">{chosenNode.note}</p>
            {chosenIncident ? (
              <p><Link className="button" to={`/incidents/${encodeURIComponent(chosenIncident.incident_id)}`}>Open the incident</Link></p>
            ) : (
              <>
                <h3>Its incidents</h3>
                <ul className="plain-list">
                  {links.filter((link) => link.entity === chosen).map((link) => (
                    <li key={link.incident_id}><Link className="mono" to={`/incidents/${encodeURIComponent(link.incident_id)}`}>{link.incident_id}</Link> ({counted(link.events, "event")})</li>
                  ))}
                </ul>
              </>
            )}
          </aside>
        )}
      </div>
      <Card title="Every line of the graph">
        <details>
          <summary>Show as table</summary>
          <table className="table">
            <caption className="sr-only">Links of the attack graph</caption>
            <thead><tr><th scope="col">Incident</th><th scope="col">Kind</th><th scope="col">Value</th><th scope="col">Suspicious events</th></tr></thead>
            <tbody>
              {links.map((link) => (
                <tr key={`${link.incident_id}|${link.entity}`}>
                  <td><Link className="mono" to={`/incidents/${encodeURIComponent(link.incident_id)}`}>{link.incident_id}</Link></td>
                  <td>{ENTITY_LABELS[link.kind]}</td>
                  <td className="mono">{link.value}</td>
                  <td>{link.events}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </Card>
    </>
  );
}
