import type { RiskAssessment } from "../api/contracts";
import { RISK_FLAG_LABELS } from "../labels";
import { LEVEL_LABELS } from "../pages/impact";

type Nist = NonNullable<RiskAssessment["nist"]>;

const STEPS = [
  { key: "certainty", name: "Certainty", means: "Is it a real attack?" },
  { key: "harm", name: "Harm", means: "Did it cause harm?" },
  { key: "likelihood", name: "Likelihood", means: "Certainty and harm" },
  { key: "impact", name: "Impact", means: "What the asset is worth to the business" },
  { key: "risk", name: "Risk", means: "Likelihood and impact" },
] as const;
const BASIS_LABELS: Record<Nist["assets"][number]["impact_basis"], string> = {
  confirmed: "confirmed",
  last_confirmed: "last confirmed, a newer one waits",
  assumed: "assumed",
  configured: "from the configuration",
};

// These two say something else for a score of the formula before NIST SP 800-30.
const FLAG_LABELS = {
  ...RISK_FLAG_LABELS,
  asset_unknown: "Impact assumed to be High: the asset is not registered, or not certain",
  outcome_unknown: "The logs do not show whether the attack worked",
};

/** The stored text is "Certainty high: why"; the level has its own column. */
const why = (reason: string) => {
  const text = reason.slice(reason.indexOf(": ") + 2);
  return text.charAt(0).toUpperCase() + text.slice(1);
};

/**
 * How NIST SP 800-30 gave this risk: the five steps for the asset that decides it, what was not
 * known, and the other attacked assets. All of it as the API stored it; nothing is computed here.
 */
export function RiskRating({ risk, nist }: { risk: RiskAssessment; nist: Nist }) {
  const [top, ...others] = nist.assets;
  if (!top) return null;
  const flags = risk.flags ?? [];
  const name = top.asset_id ?? top.asset;
  return (
    <>
      <p>
        Method: NIST SP 800-30. {name ? <>The asset that decides it is <strong className="mono">{name}</strong>.</> : "The events name no asset."}
        {(top.stride?.length ?? 0) > 0 && <> STRIDE: {top.stride.join(", ")}.</>}
      </p>
      <table className="factor-table">
        <caption>How the risk was reached</caption>
        <thead>
          <tr>
            <th scope="col">Step</th>
            <th scope="col">Level</th>
            <th scope="col">Why</th>
          </tr>
        </thead>
        <tbody>
          {STEPS.map((step, index) => (
            <tr key={step.key}>
              <th scope="row" title={step.means}>
                {step.name}
              </th>
              <td>{LEVEL_LABELS[top[step.key]]}</td>
              <td>{why(top.reasons[index] ?? "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Missing or assumed</h3>
      {flags.length === 0 ? (
        <p>Nothing: every value the rating needs was known.</p>
      ) : (
        <ul>
          {flags.map((flag) => (
            <li key={flag} title={flag}>
              {FLAG_LABELS[flag]}
            </li>
          ))}
        </ul>
      )}
      {others.length > 0 && (
        <table className="factor-table">
          <caption>
            Other attacked assets{nist.assets_rated > nist.assets.length && ` (the ${others.length} highest of ${nist.assets_rated - 1})`}
          </caption>
          <thead>
            <tr>
              <th scope="col">Asset</th>
              <th scope="col">Likelihood</th>
              <th scope="col">Impact</th>
              <th scope="col">Risk</th>
            </tr>
          </thead>
          <tbody>
            {others.map((item) => (
              <tr key={item.asset_id ?? item.asset ?? item.event_id}>
                <th scope="row" className="mono">
                  {item.asset_id ?? item.asset ?? "not named"}
                </th>
                <td>{LEVEL_LABELS[item.likelihood]}</td>
                <td>
                  {LEVEL_LABELS[item.impact]} ({BASIS_LABELS[item.impact_basis]})
                </td>
                <td>{LEVEL_LABELS[item.risk]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
