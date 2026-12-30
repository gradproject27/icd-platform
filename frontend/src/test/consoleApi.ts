import accessReview from "../../../docs/api/examples/access-review.json";
import advice from "../../../docs/api/examples/advice-list.json";
import attackGraph from "../../../docs/api/examples/attack-graph.json";
import campaigns from "../../../docs/api/examples/campaign-list.json";
import compliance from "../../../docs/api/examples/compliance.json";
import connectors from "../../../docs/api/examples/connector-list.json";
import coverage from "../../../docs/api/examples/detection-coverage.json";
import quality from "../../../docs/api/examples/rule-quality-list.json";
import catalogue from "../../../docs/api/examples/rule-catalogue.json";
import states from "../../../docs/api/examples/rule-states.json";
import facets from "../../../docs/api/examples/event-facets.json";
import events from "../../../docs/api/examples/event-search.json";
import expected from "../../../docs/api/examples/expected-activity-list.json";
import fileChanges from "../../../docs/api/examples/file-change-page.json";
import indicators from "../../../docs/api/examples/indicator-page.json";
import insights from "../../../docs/api/examples/insight-figures.json";
import operations from "../../../docs/api/examples/operations-figures.json";
import team from "../../../docs/api/examples/team-figures.json";
import playbooks from "../../../docs/api/examples/playbook-list.json";
import digest from "../../../docs/api/examples/digest.json";
import setup from "../../../docs/api/examples/setup.json";
import shifts from "../../../docs/api/examples/handover-list.json";
import sla from "../../../docs/api/examples/sla-report.json";
import targets from "../../../docs/api/examples/sla-targets.json";
import vulnerabilities from "../../../docs/api/examples/vulnerability-page.json";
import work from "../../../docs/api/examples/case-work.json";
import copilot from "../../../docs/api/examples/copilot-thread.json";
import knowledge from "../../../docs/api/examples/incident-knowledge.json";
import breach from "../../../docs/api/examples/breach-file.json";
import csirt from "../../../docs/api/examples/csirt-roles.json";
import review from "../../../docs/api/examples/incident-review.json";
import responseRules from "../../../docs/api/examples/response-rules.json";
import responseTimes from "../../../docs/api/examples/response-time-report.json";
import risks from "../../../docs/api/examples/risk-register.json";
import search from "../../../docs/api/examples/search-results.json";
import governance from "../../../docs/api/examples/governance.json";
import mappings from "../../../docs/api/examples/mappings.json";
import regulationList from "../../../docs/api/examples/regulation-list.json";
import regulationText from "../../../docs/api/examples/regulation-text.json";
import policyList from "../../../docs/api/examples/policy-list.json";
import aiModels from "../../../docs/api/examples/ai-models.json";
import budgetPlan from "../../../docs/api/examples/budget-plan.json";
import recoverySites from "../../../docs/api/examples/recovery-sites.json";
import ratingRounds from "../../../docs/api/examples/rating-rounds.json";
import ratingSheet from "../../../docs/api/examples/rating-sheet.json";
import ratingResults from "../../../docs/api/examples/rating-results.json";
import { jsonResponse } from "./fetch";
import { pathOf } from "./incidentApi";

// The backend's own answers (docs/api/examples are checked against the API by the backend's tests).
const ANSWERS: Record<string, unknown> = {
  "/access-review": accessReview,
  "/advice": advice,
  "/attack-graph": attackGraph,
  "/campaigns": campaigns,
  "/compliance": compliance,
  "/connectors": connectors,
  "/detection/coverage": coverage,
  "/detection/quality": quality,
  "/detection/rules": catalogue,
  "/detection/rule-states": states,
  "/events/facets": facets,
  "/events/search": events,
  "/expected-activity": expected,
  "/file-changes": fileChanges,
  "/indicators": indicators,
  "/metrics/insights": insights,
  "/metrics/operations": operations,
  "/metrics/team": team,
  "/playbooks": playbooks,
  "/reports/digest": digest,
  "/setup": setup,
  "/shifts": shifts,
  "/sla": sla,
  "/sla/targets": targets,
  "/vulnerabilities": vulnerabilities,
  "/risk-register": risks,
  "/csirt": csirt,
  "/governance": governance,
  "/governance/mappings": mappings,
  "/governance/regulations": regulationList,
  "/governance/regulations/1": regulationText,
  "/governance/policies": policyList,
  "/governance/ai-models": aiModels,
  "/governance/budget": budgetPlan,
  "/governance/recovery-sites": recoverySites,
  "/rating-rounds": ratingRounds,
  "/rating-rounds/1": ratingSheet,
  "/rating-rounds/2/results": ratingResults,
  "/response-rules": responseRules,
  "/metrics/response-times": responseTimes,
  "/search": search,
  "/saved-views": { items: [] },
};
const OF_AN_INCIDENT: Record<string, unknown> = { work, copilot, context: knowledge, breach, review };

/** Answers every read of the console pages; null for other paths and for writes. */
export function answerConsole(url: unknown, init?: RequestInit): Response | null {
  if (init?.method && init.method !== "GET") return null;
  const path = pathOf(url).replace(/^\/api/, "");
  const playbook = /^\/playbooks\/(.+)$/.exec(path)?.[1];
  const body =
    ANSWERS[path] ??
    OF_AN_INCIDENT[/^\/incidents\/[^/]+\/([a-z]+)$/.exec(path)?.[1] ?? ""] ??
    (playbook && playbooks.items.find((item) => item.playbook_id === playbook));
  return body ? jsonResponse(body) : null;
}
