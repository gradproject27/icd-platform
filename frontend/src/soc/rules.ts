import type { DetectionRule, RuleState } from "../api/c1";
import { getRuleStates } from "../api/console";
import { getRules } from "../api/soc";
import { useLoad } from "../hooks/useLoad";

export type RuleWithState = DetectionRule & { state: RuleState | null };

/** The rules of the release together with who switched which of them off. */
export function useRules() {
  return useLoad(async (signal) => {
    const [catalogue, states] = await Promise.all([getRules(signal), getRuleStates(signal)]);
    const byId = new Map(states.items.map((state) => [state.rule_id, state]));
    return { ...catalogue, items: catalogue.items.map((rule): RuleWithState => ({ ...rule, state: byId.get(rule.rule_id) ?? null })) };
  }, "the detection rules");
}
export const isOn = (rule: RuleWithState) => rule.state?.enabled ?? true;
