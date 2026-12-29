/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface FileChangePage {
  by_change: {
    [k: string]: number | undefined;
  };
  items: FileChange[];
  limit: number;
  offset: number;
  total: number;
}
/**
 * This interface was referenced by `FileChangePage`'s JSON-Schema
 * via the `definition` "FileChange".
 */
export interface FileChange {
  /**
   * added, modified or deleted, as Wazuh wrote it.
   */
  change: string | null;
  changed_by: string | null;
  event_id: string;
  host: string | null;
  path: string;
  /**
   * Of the file after the change.
   */
  sha256: string | null;
  suspicious: boolean;
  timestamp: string;
  upload_id: string;
}
