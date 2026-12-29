import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import summary from "../../../docs/api/examples/incident-summary.json";
import type { IncidentStatus } from "../api/contracts";
import type { IncidentSummary } from "../api/proposed";
import { INCIDENT_STATUS_LABELS, RISK_LEVEL_LABELS } from "../labels";
import { IncidentWorkspace, WorkspaceContext, type WorkspaceTab } from "./IncidentWorkspace";

const ID = "inc 1/x";
const BASE = `/incidents/${encodeURIComponent(ID)}`;

function show(current: WorkspaceTab, status?: IncidentStatus) {
  render(
    <MemoryRouter>
      <IncidentWorkspace incidentId={ID} title={`Incident ${ID}`} current={current} status={status}>
        <p>content</p>
      </IncidentWorkspace>
    </MemoryRouter>,
  );
  return screen.getByRole("navigation", { name: "Incident" });
}

describe("IncidentWorkspace", () => {
  it("keeps the page heading and links every tab to its existing route", () => {
    const tabs = show("detail", "new");
    expect(screen.getByRole("heading", { level: 1, name: `Incident ${ID}` })).toBeInTheDocument();
    const links = within(tabs).getAllByRole("link");
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["Details", BASE],
      ["AI report", `${BASE}/report`],
      ["Explanation", `${BASE}/explanation`],
      ["Tasks and playbooks", `${BASE}/work`],
      ["Copilot", `${BASE}/copilot`],
      ["Entity graph", `${BASE}/graph`],
      ["Audit trail", `${BASE}/audit`],
      ["Incident report", `${BASE}/case-report`],
    ]);
    expect(screen.getByText("content")).toBeInTheDocument();
  });

  it("marks the current tab with aria-current, and only that tab", () => {
    const tabs = show("graph", "new");
    const current = within(tabs)
      .getAllByRole("link")
      .filter((link) => link.getAttribute("aria-current") === "page");
    expect(current.map((link) => link.textContent)).toEqual(["Entity graph"]);
  });

  it("links to the pending decision while a decision is open, marked SIMULATED", () => {
    const tabs = show("report", "awaiting_human_decision");
    const decision = within(tabs).getByRole("link", { name: "Pending decision" });
    expect(decision).toHaveAttribute("href", `${BASE}/decision`);
    expect(decision).toHaveAccessibleDescription("[SIMULATED]");
    expect(within(tabs).getByText("[SIMULATED]")).toBeVisible();
  });

  it("has no decision link before the incident is read or when no decision is open", () => {
    show("audit");
    expect(screen.queryByRole("link", { name: "Pending decision" })).not.toBeInTheDocument();
  });
});

describe("WorkspaceContext", () => {
  const incident = summary as unknown as IncidentSummary;

  it("shows the state and risk as chips with the API's text and score", () => {
    render(<WorkspaceContext summary={incident} stub={false} />);
    const header = screen.getByLabelText("Incident");
    const { risk, status, incident_id } = incident.incident;
    expect(header).toHaveTextContent(incident_id);
    expect(header).toHaveTextContent(INCIDENT_STATUS_LABELS[status ?? "new"]);
    expect(header).toHaveTextContent(risk ? `${RISK_LEVEL_LABELS[risk.level]} ${risk.score}` : "Not scored");
    expect(header.querySelector(".chip--risk")).not.toBeNull();
    expect(header.querySelector(".status-chip")).not.toBeNull();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it("warns when the data comes from the stub server", () => {
    render(<WorkspaceContext summary={incident} stub />);
    expect(screen.getByRole("note")).toHaveTextContent("STUB DATA");
  });
});
