import type { ReactNode } from "react";
import type { Permission } from "../auth/roles";
import {
  IconAi,
  IconAlerts,
  IconAssets,
  IconAudit,
  IconCampaigns,
  IconCases,
  IconChart,
  IconChat,
  IconClock,
  IconCompass,
  IconConfiguration,
  IconConnector,
  IconDecoy,
  IconEntities,
  IconFileCheck,
  IconGlobe,
  IconHistory,
  IconIncidents,
  IconMatrix,
  IconOverview,
  IconPlaybook,
  IconQueue,
  IconReport,
  IconReview,
  IconRules,
  IconSearch,
  IconShield,
  IconSimulated,
  IconStart,
  IconTeam,
  IconTuning,
  IconUpload,
  IconUser,
  IconWeakness,
} from "../components/icons";
import { PAGE_LABELS } from "../labels";

/**
 * Every page of the console, once: the sidebar, the title in the top bar, the breadcrumbs and the
 * command palette read this list. `needs` only decides what is offered; the server checks again.
 */
export type NavItem = {
  to: string;
  label: string;
  /** What the page is for: the line under the title, and what the palette also searches. */
  hint: string;
  icon: ReactNode;
  needs: Permission;
  /** Second key of the "g then …" shortcut. */
  key?: string;
};
export type NavGroup = { title: string | null; items: NavItem[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    title: null,
    items: [
      { to: "/overview", label: PAGE_LABELS.overview, hint: "What needs attention now", icon: <IconOverview />, needs: "incidents.read", key: "d" },
      { to: "/insights", label: PAGE_LABELS.insights, hint: "How well detection and decisions work", icon: <IconChart />, needs: "incidents.read" },
      { to: "/operations", label: PAGE_LABELS.operations, hint: "Whether the pipeline is running", icon: <IconTuning />, needs: "configuration.read" },
    ],
  },
  {
    title: "Threat operations",
    items: [
      { to: "/alerts", label: PAGE_LABELS.alerts, hint: "What rules and source tools found", icon: <IconAlerts />, needs: "incidents.read", key: "a" },
      { to: "/review", label: PAGE_LABELS.review, hint: "Incidents that wait for a person", icon: <IconQueue />, needs: "incidents.read", key: "q" },
      { to: "/incidents", label: PAGE_LABELS.incidents, hint: "Correlated activity with its risk", icon: <IconIncidents />, needs: "incidents.read", key: "i" },
      { to: "/cases", label: PAGE_LABELS.cases, hint: "Owners, verdicts and open work", icon: <IconCases />, needs: "incidents.read", key: "c" },
      { to: "/campaigns", label: PAGE_LABELS.campaigns, hint: "Incidents that share an attacker or a target", icon: <IconCampaigns />, needs: "incidents.read" },
      { to: "/hunt", label: PAGE_LABELS.hunt, hint: "Search every stored event", icon: <IconSearch />, needs: "incidents.read_raw", key: "h" },
      { to: "/evaluate", label: PAGE_LABELS.evaluate, hint: "Try a rule on events already stored", icon: <IconHistory />, needs: "analysis.run" },
      { to: "/rules", label: PAGE_LABELS.rules, hint: "What ICD looks for, and why", icon: <IconRules />, needs: "configuration.read", key: "r" },
      { to: "/coverage", label: PAGE_LABELS.coverage, hint: "ATT&CK techniques with a rule or an alert", icon: <IconMatrix />, needs: "configuration.read" },
      { to: "/tuning", label: PAGE_LABELS.tuning, hint: "Rules that cost the most time", icon: <IconTuning />, needs: "incidents.read" },
      { to: "/shifts", label: PAGE_LABELS.shifts, hint: "Handover between analysts", icon: <IconClock />, needs: "incidents.read" },
    ],
  },
  {
    title: "Intelligence",
    items: [
      { to: "/threat-intel", label: PAGE_LABELS.threatIntel, hint: "Known bad values and where they were seen", icon: <IconGlobe />, needs: "incidents.read", key: "t" },
      { to: "/graph", label: PAGE_LABELS.graph, hint: "Hosts, accounts and addresses in open incidents", icon: <IconEntities />, needs: "incidents.read" },
      { to: "/copilot", label: PAGE_LABELS.copilot, hint: "Ask about one incident, answered from its evidence", icon: <IconChat />, needs: "incidents.read" },
      { to: "/ai-analysis", label: PAGE_LABELS.aiAnalysis, hint: "What the model wrote and how it was checked", icon: <IconAi />, needs: "incidents.read" },
      { to: "/advisor", label: PAGE_LABELS.advisor, hint: "What ICD cannot see yet", icon: <IconCompass />, needs: "configuration.read" },
      { to: "/entities", label: PAGE_LABELS.entities, hint: "The riskiest hosts, accounts and addresses", icon: <IconReview />, needs: "incidents.read", key: "e" },
      { to: "/vulnerabilities", label: PAGE_LABELS.vulnerabilities, hint: "Known weaknesses of your assets", icon: <IconWeakness />, needs: "assets.read", key: "v" },
      { to: "/risk-register", label: PAGE_LABELS.riskRegister, hint: "Mitigate, transfer, avoid or accept each risk", icon: <IconReview />, needs: "risks.read" },
    ],
  },
  {
    title: "Automation",
    items: [
      { to: "/playbooks", label: PAGE_LABELS.playbooks, hint: "Steps to follow for a kind of incident", icon: <IconPlaybook />, needs: "configuration.read", key: "p" },
      { to: "/responses", label: PAGE_LABELS.responses, hint: "Simulated actions and blocks", icon: <IconSimulated />, needs: "incidents.read" },
      { to: "/response-team", label: PAGE_LABELS.responseTeam, hint: "Who to call when something serious happens", icon: <IconTeam />, needs: "incidents.read" },
      { to: "/decoys", label: PAGE_LABELS.decoys, hint: "Bait that nobody should ever touch", icon: <IconDecoy />, needs: "incidents.read" },
      { to: "/file-integrity", label: PAGE_LABELS.fileIntegrity, hint: "Changed files, as Wazuh reported them", icon: <IconFileCheck />, needs: "incidents.read_raw" },
    ],
  },
  {
    title: "Platform",
    items: [
      { to: "/get-started", label: PAGE_LABELS.getStarted, hint: "What is set up and what is missing", icon: <IconStart />, needs: "configuration.read" },
      { to: "/connectors", label: PAGE_LABELS.connectors, hint: "Where logs come in and messages go out", icon: <IconConnector />, needs: "configuration.read" },
      { to: "/upload", label: PAGE_LABELS.upload, hint: "Send a log file by hand", icon: <IconUpload />, needs: "uploads.create", key: "u" },
      { to: "/assets", label: PAGE_LABELS.assets, hint: "What you own and how much it matters", icon: <IconAssets />, needs: "assets.read" },
      { to: "/users", label: PAGE_LABELS.users, hint: "Accounts and their roles", icon: <IconUser />, needs: "users.manage" },
      { to: "/roles", label: PAGE_LABELS.roles, hint: "Who may do what", icon: <IconShield />, needs: "configuration.read" },
      { to: "/access-review", label: PAGE_LABELS.accessReview, hint: "Accounts that nobody uses or needs", icon: <IconReview />, needs: "compliance.read" },
      { to: "/expected-activity", label: PAGE_LABELS.expected, hint: "Activity your team has explained", icon: <IconShield />, needs: "incidents.read" },
      { to: "/compliance", label: PAGE_LABELS.compliance, hint: "What the platform can prove about itself", icon: <IconShield />, needs: "compliance.read" },
      { to: "/governance", label: PAGE_LABELS.governance, hint: "Laws, controls, policies, AI models and budget", icon: <IconReview />, needs: "compliance.read" },
      { to: "/blind-rating", label: PAGE_LABELS.blindRating, hint: "Do people agree with ICD's risk levels?", icon: <IconCompass />, needs: "risks.read" },
      { to: "/team", label: PAGE_LABELS.team, hint: "Who carries which work", icon: <IconTeam />, needs: "soc.manage" },
      { to: "/sla", label: PAGE_LABELS.sla, hint: "Targets for taking and deciding incidents", icon: <IconClock />, needs: "incidents.read" },
      { to: "/digest", label: PAGE_LABELS.digest, hint: "One page for people who do not use ICD", icon: <IconReport />, needs: "incidents.read" },
      { to: "/audit-log", label: PAGE_LABELS.auditLog, hint: "Every recorded action and its proof", icon: <IconAudit />, needs: "audit.read", key: "l" },
      { to: "/configuration", label: PAGE_LABELS.configuration, hint: "How this installation is set up", icon: <IconConfiguration />, needs: "configuration.read", key: "s" },
    ],
  },
];

export const NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);

/** Pages outside the sidebar. */
const OTHER_PAGES: Record<string, { label: string; hint: string }> = {
  account: { label: PAGE_LABELS.account, hint: "Your own password" },
};

/** The page a path belongs to, by its first segment. */
export function pageOf(pathname: string): { label: string; hint: string } | null {
  const top = pathname.split("/").filter(Boolean)[0] ?? "";
  const item = NAV_ITEMS.find((candidate) => candidate.to === `/${top}`);
  if (item) return item;
  return Object.hasOwn(OTHER_PAGES, top) ? OTHER_PAGES[top]! : null;
}
