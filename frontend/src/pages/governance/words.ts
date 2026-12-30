import type { AiModelInput, ClauseState, PolicyDocument, SiteAdvice } from "../../api/c1";
import type { Tone } from "../../components/Page";

export const RESULTS: Record<ClauseState["result"], [Tone, string]> = {
  gap: ["bad", "Gap: no control"],
  drift: ["bad", "An attack got through"],
  attention: ["warn", "Needs attention"],
  unknown: ["quiet", "A person must check"],
  holds: ["ok", "Holds"],
};
export const TIERS: Record<PolicyDocument["tier"], string> = { policy: "Policy", standard: "Standard", procedure: "Procedure" };
export const SITES: Record<SiteAdvice["site"], string> = { cold: "Cold site", warm: "Warm site", hot: "Hot site", mirrored: "Mirrored site" };
export const MODEL_FIELDS: readonly [Exclude<keyof AiModelInput, "model_id" | "version">, string][] = [
  ["owner", "Who answers for it?"],
  ["purpose", "What is it for?"],
  ["data", "Which data does it get, and how is that kept small?"],
  ["limits", "What may it never do by itself?"],
  ["injection", "What protects it from instructions hidden in the data?"],
  ["laws", "What do the laws on personal data ask here?"],
];
