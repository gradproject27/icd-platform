/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * `intact` covers the records inside the chain. Records cut off at the end need a checkpoint
 * kept outside this system (python -m app.audit verify --checkpoint).
 */
export interface AuditVerification {
  backfilled: number;
  checked: number;
  head_hash: string;
  head_position: number;
  intact: boolean;
  problems: string[];
  verified_at: string;
}
