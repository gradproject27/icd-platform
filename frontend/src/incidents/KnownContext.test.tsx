import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import knowledge from "../../../docs/api/examples/incident-knowledge.json";
import { jsonResponse, mockFetch } from "../test/fetch";
import { KnownContext } from "./KnownContext";

function show(answer: object) {
  mockFetch().mockImplementation(async () => jsonResponse(answer));
  render(
    <MemoryRouter>
      <KnownContext incidentId={knowledge.incident_id} />
    </MemoryRouter>,
  );
}

it("shows which weakness is verified, its CVSS and EPSS as information, and where nothing is known", async () => {
  show(knowledge);
  expect(await screen.findByText("Verified")).toBeInTheDocument();
  const box = screen.getByRole("region", { name: "Threat intel and weaknesses" });
  expect(box).toHaveTextContent("open on asset-web-01CVSS 10.0, EPSS 94% (2026-12-29). Information only.");
  expect(box).toHaveTextContent("No weakness information for asset-app-01.");
});

it("says when nothing matches", async () => {
  show({ ...knowledge, indicators: [], weaknesses: [], no_information: [] });
  expect(await screen.findByText(/No stored indicator, decoy or open weakness/)).toBeInTheDocument();
});
