import type { IncidentStatus } from "../api/contracts";
import { INCIDENT_STATUS_LABELS } from "../labels";

export function StatusChip({ status }: { status: IncidentStatus }) {
  return (
    <span className={`status-chip status-chip--${status}`}>
      <span className="status-chip__mark" aria-hidden="true" />
      <span>{INCIDENT_STATUS_LABELS[status]}</span>
    </span>
  );
}
