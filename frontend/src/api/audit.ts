import type { AuditEventType, AuditPage, AuditVerification } from "./c1";
import { request } from "./client";

export function getAuditPage(
  { eventType, actor, before }: { eventType: AuditEventType | null; actor: string; before: number | null },
  signal?: AbortSignal,
): Promise<AuditPage> {
  const query = new URLSearchParams({ limit: "100" });
  if (eventType) query.set("event_type", eventType);
  if (actor) query.set("actor", actor);
  if (before !== null) query.set("before", String(before));
  return request<AuditPage>(`/audit/records?${query}`, { signal });
}

/** Recomputes the whole chain on the server, so it may take a while. */
export const verifyAudit = () => request<AuditVerification>("/audit/verification", { timeoutMs: 120_000 });
