import { useEffect, useState } from "react";
import type { ScenarioId } from "../api/contracts";
import { ApiError } from "../api/errors";
import { getIncidentCounts } from "../api/incidents";
import type { IncidentCounts } from "../api/c1";
import { rolesWith } from "../auth/roles";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { PageHeader } from "../components/Page";
import { PageState } from "../components/PageState";
import { RoleGate } from "../components/RoleGate";
import { ScenarioMetaTable } from "../incidents/ScenarioMeta";
import { STUB_BANNER } from "../incidents/format";
import { SCENARIO_LABELS, PAGE_LABELS } from "../labels";

// Configuration, read-only (S8-D13). The API serves no configuration yet (gap: GET /config/risk,
// C3), so this page shows only what the incidents carry: which risk and correlation configuration
// versions scored and grouped them (AS-04). It never shows thresholds or weights as literals.
// The fixed window and the catalogue are the response spec's (OD-17, OD-20). Every role
// may read it.

type LoadState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; counts: IncidentCounts; stub: boolean };

const SCENARIOS = Object.keys(SCENARIO_LABELS) as ScenarioId[];

/** Incidents per version, most used first; `missing` names the incidents without one. */
function versionRows(counts: Record<string, number | undefined>, total: number, missing: string): [string, number][] {
  const rows = Object.entries(counts).map(([version, count]): [string, number] => [version, count ?? 0]);
  const without = total - rows.reduce((sum, [, count]) => sum + count, 0);
  if (without > 0) rows.push([missing, without]);
  return rows.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

export function ConfigurationPage() {
  const current = useCurrentUser();
  return (
    <section>
      <PageHeader title={PAGE_LABELS.configuration}>Read-only. What configured the risk scores, the grouping and the simulated responses.</PageHeader>
      <RoleGate current={current} allowed={rolesWith("configuration.read")} what="the configuration">
        <Configuration />
      </RoleGate>
    </section>
  );
}

function Configuration() {
  const allowed = can(useCurrentUser(), "incidents.read");
  const [load, setLoad] = useState<LoadState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!allowed) return;
    const controller = new AbortController();
    getIncidentCounts(controller.signal).then(
      ({ data, stub }) => setLoad({ kind: "ready", counts: data, stub }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const reason = error instanceof ApiError ? error.message : "Unexpected error.";
        setLoad({ kind: "error", message: `Could not load the configuration versions. ${reason}` });
      },
    );
    return () => controller.abort();
  }, [attempt, allowed]);

  return (
    <>
      <section className="box" aria-labelledby="config-versions">
        <h2 id="config-versions">Versions in use</h2>
        {!allowed && <p className="muted">They are counted from the incidents, which your role cannot see.</p>}
        {allowed && load.kind === "loading" && <PageState kind="loading" message="Loading the configuration versions…" />}
        {load.kind === "error" && (
          <PageState
            kind="error"
            message={load.message}
            onRetry={() => {
              setLoad({ kind: "loading" });
              setAttempt((value) => value + 1);
            }}
          />
        )}
        {load.kind === "ready" && load.stub && (
          <p className="stub-banner" role="note">
            {STUB_BANNER}
          </p>
        )}
        {load.kind === "ready" && load.counts.total === 0 && (
          <PageState kind="empty" message="No incidents yet, so no configuration version is in use." />
        )}
        {load.kind === "ready" && load.counts.total > 0 && (
          <>
            <p className="muted">From the {load.counts.total} stored incidents. Every value change creates a new version.</p>
            <VersionTable
              caption="Risk configuration (risk.toml)"
              rows={versionRows(load.counts.risk_config_versions, load.counts.total, "Not scored")}
            />
            <VersionTable
              caption="Correlation configuration (correlation.toml)"
              rows={versionRows(load.counts.correlation_config_versions, load.counts.total, "Not recorded")}
            />
          </>
        )}
        <p className="note">
          Thresholds and weights are set in reviewed files that ship with the release, not on this page.
        </p>
      </section>

      <section className="box" aria-labelledby="config-window">
        <h2 id="config-window">Response window</h2>
        <p>60 seconds, fixed by the server. No role can change it.</p>
      </section>

      <section className="box" aria-labelledby="config-catalogue">
        <h2 id="config-catalogue">
          Response catalogue v0 <span className="simulated-badge">[SIMULATED]</span>
        </h2>
        <p className="muted">Every scenario is a simulation. S4 is never selected automatically (OD-20).</p>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Scenario</th>
              <th scope="col">Simulated behaviour</th>
            </tr>
          </thead>
          <tbody>
            {SCENARIOS.map((id) => (
              <tr key={id}>
                <th scope="row">{id}</th>
                <td>{SCENARIO_LABELS[id]} (SIMULATED)</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <ScenarioMetaTable />
    </>
  );
}

function VersionTable({ caption, rows }: { caption: string; rows: [string, number][] }) {
  return (
    <table className="table">
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Version</th>
          <th scope="col">Incidents</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([version, count]) => (
          <tr key={version}>
            <th scope="row">{version}</th>
            <td>{count}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
