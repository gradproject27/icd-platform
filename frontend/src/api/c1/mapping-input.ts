/* GENERATED from docs/api/schemas by scripts/gen-contract-types.mjs. Do not edit by hand. */

export interface MappingInput {
  difference?: string | null;
  reason: string;
  relation: "equivalent" | "overlapping" | "partial" | "conflicting";
  source: string;
  target: string;
}
