/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

/**
 * `content` is the report file, byte for byte. Its SHA-256 is `sha256` and is in the audit
 * trail, so a copy can be checked at any time (GET /audit/exports/{sha256}).
 */
export interface ReportExport {
  content: string;
  filename: string;
  record_id: string;
  sha256: string;
}
