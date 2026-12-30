import { Chips, PageHeader } from "../components/Page";
import { oneOf, useUrlFilters } from "../hooks/useUrlFilters";
import { PAGE_LABELS } from "../labels";
import { BudgetTab } from "./governance/BudgetTab";
import { MappingsTab } from "./governance/MappingsTab";
import { ModelsTab } from "./governance/ModelsTab";
import { PoliciesTab } from "./governance/PoliciesTab";
import { RecoveryTab } from "./governance/RecoveryTab";
import { RegulationsTab } from "./governance/RegulationsTab";
import { StandardsTab } from "./governance/StandardsTab";

const TABS = [
  ["standards", "Standards and gaps"],
  ["controls", "From clause to risk"],
  ["mappings", "Mappings and conflicts"],
  ["regulations", "New regulation"],
  ["policies", "Policies"],
  ["models", "AI models"],
  ["budget", "Budget"],
  ["recovery", "Recovery and contracts"],
] as const;
type Tab = (typeof TABS)[number][0];

/** The paperwork behind security: what the laws ask, what ICD can show, and what people decided. */
export function GovernancePage() {
  const filters = useUrlFilters();
  const tab = oneOf<Tab>(filters.get("tab"), TABS.map(([key]) => key)) ?? "standards";
  return (
    <section>
      <PageHeader title={PAGE_LABELS.governance}>
        What laws and standards ask, which control answers it, and the evidence for that. Nothing on this page changes a risk score, and no AI decides here. ICD certifies nothing: a person, and for laws a lawyer, has the last word.
      </PageHeader>
      <Chips label="Part" value={tab} options={TABS} onChange={(value) => filters.open(`tab=${value}`)} />
      {(tab === "standards" || tab === "controls") && <StandardsTab view={tab} />}
      {tab === "mappings" && <MappingsTab />}
      {tab === "regulations" && <RegulationsTab />}
      {tab === "policies" && <PoliciesTab />}
      {tab === "models" && <ModelsTab />}
      {tab === "budget" && <BudgetTab />}
      {tab === "recovery" && <RecoveryTab />}
    </section>
  );
}
