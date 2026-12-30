import type { UserRole } from "../api/contracts";
import { ROLE_LABELS } from "../labels";

// Who may do what, copied from the server's matrix (backend/app/auth/permissions.py);
// roles.test.ts fails when the two differ. The dashboard only hides and explains with it: the
// server checks every request.

const ALL: readonly UserRole[] = ["soc_analyst", "soc_manager", "risk_owner", "auditor", "system_administrator"];
const without = (...roles: UserRole[]) => ALL.filter((role) => !roles.includes(role));

export const ROLES_WITH = {
  "incidents.read": without("system_administrator"),
  "incidents.read_raw": without("risk_owner", "system_administrator"),
  "incidents.decide": ["soc_analyst"],
  "incidents.close": ["soc_analyst", "soc_manager"],
  "cases.work": ["soc_analyst", "soc_manager"],
  "incidents.export": ["soc_analyst", "soc_manager", "auditor"],
  "analysis.run": ["soc_analyst", "soc_manager"],
  "incidents.read_audit": without("risk_owner"),
  "uploads.read": without("risk_owner"),
  "uploads.create": ["soc_analyst", "system_administrator"],
  "assets.read": ALL,
  "assets.write": ["risk_owner", "system_administrator"],
  "assets.confirm": ["risk_owner"],
  "configuration.read": ALL,
  "audit.read": ["auditor", "system_administrator"],
  "users.manage": ["system_administrator"],
  "detection.manage": ["soc_manager"],
  "intel.write": ["soc_analyst", "soc_manager"],
  "connectors.manage": ["system_administrator"],
  "soc.manage": ["soc_manager"],
  "compliance.read": without("soc_analyst"),
  "risks.read": without("system_administrator"),
  "risks.write": ["soc_analyst", "soc_manager", "risk_owner"],
  "risks.sign": ["risk_owner"],
  "breaches.confirm": ["soc_manager", "risk_owner"],
  "governance.write": ["soc_manager", "risk_owner"],
  "governance.approve": ["risk_owner"],
  "ratings.give": ["soc_analyst", "soc_manager", "risk_owner"],
} as const satisfies Record<string, readonly UserRole[]>;

export type Permission = keyof typeof ROLES_WITH;

/** The roles an account can have; security_engineer is retired and only names old records. */
export const ASSIGNABLE_ROLES = ALL;

export const rolesWith = (permission: Permission): readonly UserRole[] => ROLES_WITH[permission];

/** "Security Analyst and Security Manager", for messages. */
export function rolesText(roles: readonly UserRole[]): string {
  const names = roles.map((role) => ROLE_LABELS[role]);
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}
