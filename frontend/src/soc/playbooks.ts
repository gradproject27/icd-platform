import type { Playbook } from "../api/c1";
import { RISK_LEVEL_LABELS } from "../labels";

export const scopeText = ({ applies_to: scope }: Pick<Playbook, "applies_to">) => {
  const types = scope.incident_types?.length ? scope.incident_types.join(", ") : "Every incident type";
  return scope.min_level ? `${types}, from ${RISK_LEVEL_LABELS[scope.min_level]} risk` : types;
};
