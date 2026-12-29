import type { ConfidenceEvidence, RatedAsset } from "../api/c1";
import { rolesText, rolesWith } from "../auth/roles";
import { can, useCurrentUser } from "../auth/useCurrentUser";
import { Link } from "react-router";

const percent = (value: number) => `${Math.round(value * 100)}%`;
const FIELD_LABELS: Record<string, string> = {
  host: "host name",
  user: "user",
  src_ip: "source address",
  dst_ip: "destination address",
};
const fieldText = (name: string) => FIELD_LABELS[name] ?? name;

const MATCH_LABELS: Record<RatedAsset["status"], string> = {
  matched: "Registered",
  uncertain: "Uncertain: only an address that may change hands",
  ambiguous: "Ambiguous: the names point to different assets",
  unknown: "Not in the asset register",
};

/**
 * What the two judgements beside the risk rest on: which assets the business impact is about, and
 * how the confidence of the AI report was reached. As the API stored them; nothing is computed.
 */
export function Assessment({ evidence }: { evidence: ConfidenceEvidence | null }) {
  if (evidence === null) return null;
  return (
    <>
      <AssetBox assets={evidence.assets ?? []} />
      <ConfidenceBox evidence={evidence} />
    </>
  );
}

function AssetBox({ assets }: { assets: RatedAsset[] }) {
  const mayWrite = can(useCurrentUser(), "assets.write");
  const missing = assets.some((asset) => asset.status !== "matched");
  return (
    <section className="box" aria-labelledby="assets-heading">
      <h2 id="assets-heading">Assets behind the impact</h2>
      {assets.length === 0 ? (
        <p>None recorded with this score, so the worst-case impact applies.</p>
      ) : (
        <ul className="plain-list">
          {assets.map((asset) => (
            <li key={`${asset.name}-${asset.asset_id ?? asset.status}`}>
              <strong className="mono">{asset.name}</strong>: {MATCH_LABELS[asset.status]}
              {asset.asset_id && (
                <>
                  {" "}
                  as <span className="mono">{asset.asset_id}</span>, tier {asset.criticality_tier}, {asset.business_function},
                  owner {asset.owner}
                </>
              )}
              {asset.protected && <strong> Protected: never isolated automatically.</strong>}
              <br />
              <span className="muted">{asset.explanation}</span>
            </li>
          ))}
        </ul>
      )}
      {missing && (
        <p className="muted">
          ICD assumes the worst about these and never isolates them automatically.{" "}
          {mayWrite ? (
            <Link to="/assets">Open the asset register</Link>
          ) : (
            `A ${rolesText(rolesWith("assets.write")).replace(" and ", " or ")} can register them.`
          )}
        </p>
      )}
    </section>
  );
}

function ConfidenceBox({ evidence: { confidence, basis } }: { evidence: ConfidenceEvidence }) {
  return (
    <section className="box" aria-labelledby="confidence-heading">
      <h2 id="confidence-heading">How the confidence was reached</h2>
      {confidence === null ? (
        <p>There is no confidence until the AI analysis succeeds.</p>
      ) : basis === null ? (
        <p>Not recorded: the report was stored before ICD kept this.</p>
      ) : (
        <>
          <p>
            <strong>{percent(confidence)}</strong> means how far the evidence supports the AI report. It is not the
            likelihood of an attack, and it does not change the risk score.
          </p>
          <ul className="plain-list">
            <li>{percent(basis.grounding_rate)} of the report&apos;s factual claims are supported by the events they cite.</li>
            <li>
              {percent(basis.completeness)} of the needed fields are present on the {basis.judged_events} judged events (
              {basis.required_fields.map(fieldText).join(", ")}).
            </li>
            {Object.entries(basis.missing).map(([name, count]) => (
              <li key={name}>
                {count} of them have no {fieldText(name)}.
              </li>
            ))}
            {basis.not_recorded_by_source.length > 0 && (
              <li>This kind of source never records: {basis.not_recorded_by_source.map(fieldText).join(", ")}.</li>
            )}
            {basis.insufficient_evidence && <li>The AI said the evidence is not enough, so the confidence is zero.</li>}
          </ul>
        </>
      )}
    </section>
  );
}
