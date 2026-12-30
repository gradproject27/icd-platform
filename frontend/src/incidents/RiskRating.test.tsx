import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import type { RiskAssessment } from "../api/contracts";
import { RiskRating } from "./RiskRating";

type Nist = NonNullable<RiskAssessment["nist"]>;

const gateway: Nist["assets"][number] = {
  asset: "10.20.10.11",
  asset_id: "pay-gw-01",
  event_id: "e-1",
  attack_type: "Exploit Public-Facing Application",
  stage: "exploitation",
  stride: ["Tampering", "Elevation of privilege"],
  outcome: "unknown",
  certainty: "high",
  harm: "moderate",
  likelihood: "moderate",
  impact: "very_high",
  impact_part: "highest",
  impact_basis: "confirmed",
  risk: "high",
  reasons: [
    "Certainty high: detection confidence 0.80",
    "Harm moderate: stage exploitation, the logs do not show whether it worked",
    "Likelihood moderate: certainty and harm (NIST Table G-5)",
    "Impact very high: confirmed by the Risk Owner",
    "Risk high: likelihood and impact (NIST Table I-2)",
  ],
  missing: ["outcome_unknown"],
};
const other: Nist["assets"][number] = {
  ...gateway,
  asset: "ws-9",
  asset_id: null,
  impact: "high",
  impact_basis: "assumed",
  risk: "moderate",
  missing: ["asset_unknown", "outcome_unknown"],
};
const risk = (nist: Nist, flags: RiskAssessment["flags"]): RiskAssessment => ({
  score: 80,
  level: "high",
  factors: [{ name: "likelihood", value: 0.5, weight: 1, contribution: 50 }],
  config_version: "nist-v1",
  computed_at: "2026-12-30T00:00:00Z",
  flags,
  nist,
});

function show(nist: Nist, flags: RiskAssessment["flags"]) {
  render(<RiskRating risk={risk(nist, flags)} nist={nist} />);
}

it("shows the five steps with their level and reason", () => {
  show({ assets: [gateway], assets_rated: 1 }, []);
  const table = screen.getByRole("table", { name: "How the risk was reached" });
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((row) => row.textContent)).toEqual([
    "CertaintyHighDetection confidence 0.80",
    "HarmModerateStage exploitation, the logs do not show whether it worked",
    "LikelihoodModerateCertainty and harm (NIST Table G-5)",
    "ImpactVery highConfirmed by the Risk Owner",
    "RiskHighLikelihood and impact (NIST Table I-2)",
  ]);
  expect(screen.getByText("pay-gw-01")).toBeInTheDocument();
  expect(screen.getByText(/STRIDE: Tampering, Elevation of privilege/)).toBeInTheDocument();
  expect(screen.getByText("Nothing: every value the rating needs was known.")).toBeInTheDocument();
  expect(screen.queryByRole("table", { name: /Other attacked assets/ })).not.toBeInTheDocument();
});

it("says what was assumed and lists the other assets", () => {
  show({ assets: [gateway, other], assets_rated: 14 }, ["asset_unknown", "outcome_unknown", "impact_unconfirmed"]);
  expect(screen.getByText("Impact assumed to be High: the asset is not registered, or not certain")).toBeInTheDocument();
  expect(screen.getByText("The logs do not show whether the attack worked")).toBeInTheDocument();
  expect(screen.getByText(/Impact waiting for the Risk Owner/)).toBeInTheDocument();
  const table = screen.getByRole("table", { name: "Other attacked assets (the 1 highest of 13)" });
  expect(within(table).getByRole("row", { name: /ws-9/ })).toHaveTextContent("ModerateHigh (assumed)Moderate");
});
