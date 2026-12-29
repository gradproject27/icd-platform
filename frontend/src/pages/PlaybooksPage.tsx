import { Link, useNavigate } from "react-router";
import { listPlaybooks, updatePlaybook } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { SearchFilter } from "../components/Filters";
import { IconPlaybook } from "../components/icons";
import { Badge, Chips, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow, Switch } from "../components/Page";
import { formatLocalDateTime } from "../countdown/clock";
import { useAction } from "../hooks/useAction";
import { useLoad } from "../hooks/useLoad";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS } from "../labels";
import { scopeText } from "../soc/playbooks";

/** Written procedures. A playbook gives people tasks; it never starts an action by itself. */
export function PlaybooksPage() {
  const mayManage = can(useCurrentUser(), "soc.manage");
  const navigate = useNavigate();
  const { load, reload } = useLoad((signal) => listPlaybooks(signal), "the playbooks");
  const { busy, notice, run } = useAction();
  const filters = useUrlFilters();
  const state = oneOf(filters.get("state"), ["on", "off"] as const);
  const q = filters.get("q").toLowerCase();
  return (
    <section>
      <PageHeader title={PAGE_LABELS.playbooks} actions={mayManage && <button type="button" className="button--primary" onClick={() => navigate("/playbooks/new")}>New playbook</button>}>
        The steps your team follows for a kind of incident. Started on an incident, a playbook becomes a task list; every step is done by a person.
      </PageHeader>
      <NoticeLine notice={notice} />
      <Loaded load={load} reload={reload} what="the playbooks">
        {({ items }) => {
          const shown = items.filter(
            (item) => (!state || (item.enabled ?? true) === (state === "on")) && (!q || `${item.name} ${item.description} ${item.applies_to.incident_types?.join(" ")}`.toLowerCase().includes(q)),
          );
          return (
            <>
              <StatRow>
                <Stat label="Playbooks" value={items.length} tone="accent" />
                <Stat label="In use" value={items.filter((item) => item.enabled ?? true).length} note="Offered on incidents" tone="ok" />
                <Stat label="Started" value={items.reduce((sum, item) => sum + item.runs, 0)} note="On incidents, in total" />
                <Stat label="Finished" value={items.reduce((sum, item) => sum + item.finished_runs, 0)} note="Every task done or skipped" />
              </StatRow>
              <div className="toolbar">
                <SearchFilter name="Find playbooks" label="Name, text or incident type" value={filters.get("q")} onSearch={(text) => filters.set("q", text)} />
                <Chips label="State" value={state ?? ""} options={[["", "All"], ["on", "In use"], ["off", "Switched off"]]} onChange={(value) => filters.set("state", value)} />
              </div>
              {shown.length === 0 && <Empty title={items.length ? "Nothing matches these filters" : "No playbook is written yet"} icon={<IconPlaybook />} />}
              <ul className="rule-list" aria-label="Playbooks">
                {shown.map((item) => {
                  const on = item.enabled ?? true;
                  return (
                    <li key={item.playbook_id} className={on ? "rule-card" : "rule-card rule-card--off"}>
                      <div className="rule-card__main">
                        <h2><Link to={`/playbooks/${encodeURIComponent(item.playbook_id)}`}>{item.name}</Link></h2>
                        <p>{item.description}</p>
                        <p className="rule-card__facts">
                          <Badge tone="accent">{counted(item.steps.length, "step")}</Badge> <Badge tone="violet">{scopeText(item)}</Badge>{" "}
                          <span className="muted">Version {item.version}, {item.updated_by}, {formatLocalDateTime(item.updated_at).slice(0, 10)}</span>
                        </p>
                      </div>
                      <div className="rule-card__side">
                        <span className="muted">{item.runs === 0 ? "Never started" : `Started ${item.runs}, finished ${item.finished_runs}`}</span>
                        {mayManage ? (
                          <Switch
                            label={`${item.name} is in use`}
                            on={on}
                            disabled={busy}
                            onChange={(enabled) => {
                              const { name, description, applies_to, steps } = item;
                              void run(updatePlaybook(item.playbook_id, item.version, { name, description, applies_to, steps, enabled }), `${name} is ${enabled ? "in use" : "switched off"}.`, reload);
                            }}
                          />
                        ) : (
                          <Badge tone={on ? "ok" : "warn"}>{on ? "In use" : "Switched off"}</Badge>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </>
          );
        }}
      </Loaded>
    </section>
  );
}
