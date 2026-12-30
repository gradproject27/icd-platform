import { Link } from "react-router";
import { ASSIGNABLE_ROLES, ROLES_WITH, type Permission } from "../auth/roles";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { PageHeader } from "../components/Page";
import { PAGE_LABELS, ROLE_LABELS } from "../labels";

const PERMISSION_TEXT: Record<Permission, string> = {
  "incidents.read": "See alerts, incidents and figures",
  "incidents.read_raw": "Read original log lines and search events",
  "incidents.decide": "Approve or reject a simulated response",
  "incidents.close": "Close a resolved incident",
  "cases.work": "Take incidents, write notes, tasks and verdicts",
  "incidents.export": "Export an incident report",
  "analysis.run": "Start an AI analysis, ask the Copilot, try a rule",
  "incidents.read_audit": "Read the audit trail of an incident",
  "uploads.read": "See uploads and jobs",
  "uploads.create": "Upload log files",
  "assets.read": "See assets and vulnerabilities",
  "assets.write": "Change assets and vulnerabilities",
  "assets.confirm": "Confirm the business impact of an asset",
  "configuration.read": "See rules, playbooks and settings",
  "audit.read": "Read and verify the whole audit log",
  "users.manage": "Create accounts, give roles, review access",
  "detection.manage": "Switch rules, mark expected activity",
  "intel.write": "Add indicators and decoys",
  "connectors.manage": "Add and switch connectors",
  "soc.manage": "Write playbooks, set targets, see the workload",
  "compliance.read": "See compliance and the access review",
  "risks.read": "See the risk register",
  "risks.write": "Put risks on the register, choose a treatment",
  "risks.sign": "Sign the acceptance of a risk, or close it (never one's own proposal)",
  "breaches.confirm": "Confirm that personal data was exposed, which starts the reporting clocks",
  "governance.write": "Write policies, map standards, add regulations, describe AI models, plan the budget",
  "governance.approve": "Approve policies and AI models (never one's own text)",
  "ratings.give": "Take part in a blind rating (never in one's own round)",
};

export function RolesPage() {
  const current = useCurrentUser();
  const mayManage = can(current, "users.manage");
  const mine = current.kind === "known" ? current.role : null;
  return (
    <section>
      <PageHeader title={PAGE_LABELS.roles} actions={mayManage && <Link className="button" to="/users">Accounts</Link>}>
        One account has one role. The roles are fixed on purpose: nobody can both administer the platform and decide on an incident. The server checks every request against this table.
      </PageHeader>
      <div className="data-table-wrap">
        <table className="table data-table role-table">
          <caption className="sr-only">Permissions of each role</caption>
          <thead>
            <tr>
              <th scope="col">Permission</th>
              {ASSIGNABLE_ROLES.map((role) => <th key={role} scope="col">{ROLE_LABELS[role]}{role === mine && <span className="cell-note">You</span>}</th>)}
            </tr>
          </thead>
          <tbody>
            {(Object.keys(PERMISSION_TEXT) as Permission[]).map((permission) => (
              <tr key={permission}>
                <th scope="row">{PERMISSION_TEXT[permission]}<code className="cell-note">{permission}</code></th>
                {ASSIGNABLE_ROLES.map((role) => {
                  const yes = (ROLES_WITH[permission] as readonly string[]).includes(role);
                  return <td key={role} className={yes ? "role-table__yes" : "role-table__no"}>{yes ? "Yes" : "No"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
