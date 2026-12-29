import { useState } from "react";
import { Link } from "react-router";
import type { DetectionRule, Severity } from "../api/c1";
import { switchRule } from "../api/console";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { counted } from "../components/count";
import { AlertSeverity } from "../components/AlertChips";
import { SearchFilter, SelectFilter } from "../components/Filters";
import { Badge, Chips, Empty, Loaded, NoticeLine, PageHeader, Stat, StatRow, Switch } from "../components/Page";
import { RelativeAbsoluteTime } from "../components/RelativeAbsoluteTime";
import { formText, useAction } from "../hooks/useAction";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { DATASET_LABELS, LIVE_SOURCES, PAGE_LABELS, SEVERITY_LABELS } from "../labels";
import { Dialog } from "../shell/Dialog";
import { isOn, useRules, type RuleWithState } from "../soc/rules";

const SEVERITIES = Object.keys(SEVERITY_LABELS) as Severity[];
const sourcesText = (rule: DetectionRule) => rule.sources.map((source) => (DATASET_LABELS as Record<string, string>)[source] ?? source).join(", ");

/** What ICD can detect, and just as much what it cannot. The content of a rule changes with a release. */
export function RulesPage() {
  const { load, reload } = useRules();
  const mayManage = can(useCurrentUser(), "detection.manage");
  const filters = useUrlFilters();
  const severity = oneOf(filters.get("severity"), SEVERITIES);
  const source = oneOf(filters.get("source"), LIVE_SOURCES);
  const state = oneOf(filters.get("state"), ["on", "off"] as const);
  const q = filters.get("q").toLowerCase();
  const [switching, setSwitching] = useState<RuleWithState | null>(null);

  return (
    <section>
      <PageHeader
        title={PAGE_LABELS.rules}
        actions={
          <>
            <Link className="button" to="/evaluate">Try a rule on history</Link>
            <Link className="button" to="/coverage">MITRE coverage</Link>
          </>
        }
      >
        ICD raises an alert only for what is on this list. Rules are fixed and versioned: a change is reviewed and tested like any
        other change of the product.
      </PageHeader>
      <Loaded load={load} reload={reload} what="the rules">
        {({ items, config_version, sha256 }) => {
          const shown = items.filter(
            (rule) =>
              (!severity || rule.severity === severity) &&
              (!source || rule.sources.includes(source)) &&
              (!state || isOn(rule) === (state === "on")) &&
              (!q || `${rule.title} ${rule.description} ${rule.technique_id} ${rule.attack_type} ${rule.rule_id}`.toLowerCase().includes(q)),
          );
          const off = items.filter((rule) => !isOn(rule)).length;
          return (
            <>
              <StatRow>
                <Stat label="Rules" value={items.length} note={`Version ${config_version}`} />
                <Stat label="Active" value={items.length - off} note="Checked on every new event" tone="ok" />
                <Stat label="Switched off" value={off} note={off ? "Nothing is detected by them" : "None"} tone="warn" />
                <Stat label="Raised an alert" value={items.filter((rule) => rule.alert_count > 0).length} note="At least once" tone="accent" />
              </StatRow>
              <div className="toolbar">
                <SearchFilter name="Find rules" label="Name, technique or text" value={filters.get("q")} onSearch={(text) => filters.set("q", text)} />
                <SelectFilter label="Reads" value={source ?? ""} options={LIVE_SOURCES.map((key) => [key, DATASET_LABELS[key]] as const)} onChange={(value) => filters.set("source", value)} />
                <SelectFilter label="State" value={state ?? ""} options={[["on", "Active"], ["off", "Switched off"]]} onChange={(value) => filters.set("state", value)} />
              </div>
              <Chips label="Severity" value={severity ?? ""} options={[["", "All severities"], ...SEVERITIES.map((key) => [key, SEVERITY_LABELS[key]] as const)]} onChange={(value) => filters.set("severity", value)} />
              {shown.length === 0 && <Empty title="No rule matches these filters" />}
              <ul className="rule-list" aria-label="Detection rules">
                {shown.map((rule) => (
                  <RuleCard key={rule.rule_id} rule={rule} onSwitch={mayManage ? () => setSwitching(rule) : undefined} />
                ))}
              </ul>
              <p className="muted">
                {items.length} rules, version {config_version}, fingerprint <code title={sha256}>{sha256.slice(0, 16)}</code>. Every alert
                keeps the version and fingerprint that raised it.
              </p>
            </>
          );
        }}
      </Loaded>
      {switching && (
        <SwitchDialog
          rule={switching}
          onClose={() => setSwitching(null)}
          onDone={() => {
            setSwitching(null);
            reload();
          }}
        />
      )}
    </section>
  );
}

function RuleCard({ rule, onSwitch }: { rule: RuleWithState; onSwitch?: () => void }) {
  const on = isOn(rule);
  return (
    <li className={on ? "rule-card" : "rule-card rule-card--off"}>
      <div className="rule-card__main">
        <h2>
          <Link to={`/rules/${encodeURIComponent(rule.rule_id)}`}>{rule.title}</Link>
        </h2>
        <p>{rule.description}</p>
        <p className="rule-card__facts">
          <AlertSeverity severity={rule.severity} /> <Badge tone="violet">{rule.technique_id}</Badge> <Badge>{sourcesText(rule)}</Badge>{" "}
          <code>{rule.rule_id}</code>
        </p>
      </div>
      <div className="rule-card__side">
        <span>
          {rule.alert_count > 0 ? (
            <Link to={`/alerts?rule=${encodeURIComponent(rule.rule_id)}`} aria-label={`${counted(rule.alert_count, "alert")} of ${rule.title}`}>
              {rule.alert_count} {rule.alert_count === 1 ? "alert" : "alerts"}
            </Link>
          ) : (
            <span className="muted">No alerts</span>
          )}
          {rule.last_alert_at && (
            <span className="cell-note">
              Last <RelativeAbsoluteTime iso={rule.last_alert_at} />
            </span>
          )}
        </span>
        {onSwitch ? <Switch label={`${rule.title} is active`} on={on} onChange={onSwitch} /> : <Badge tone={on ? "ok" : "warn"}>{on ? "Active" : "Switched off"}</Badge>}
      </div>
    </li>
  );
}

function SwitchDialog({ rule, onClose, onDone }: { rule: RuleWithState; onClose: () => void; onDone: () => void }) {
  const { busy, notice, run } = useAction();
  const on = isOn(rule);
  return (
    <Dialog title={on ? "Switch this rule off?" : "Switch this rule on?"} onClose={onClose}>
      <form
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          void run(switchRule(rule.rule_id, !on, formText(event.currentTarget)("reason")), "Saved.", onDone);
        }}
      >
        <p>
          <strong>{rule.title}</strong>
        </p>
        <p>
          {on
            ? "ICD will no longer raise alerts for this in new logs. Alerts and incidents that exist stay as they are. For one known host or account, expected activity is the narrower choice."
            : "ICD checks new logs with this rule again. Logs that arrived while it was off are not checked afterwards."}
        </p>
        <NoticeLine notice={notice} />
        <label className="field">
          Why
          <textarea name="reason" rows={2} maxLength={1000} required autoFocus />
        </label>
        <div className="row-actions">
          <button type="submit" className="button--primary" disabled={busy}>
            {on ? "Switch it off" : "Switch it on"}
          </button>
          <button type="button" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </Dialog>
  );
}
