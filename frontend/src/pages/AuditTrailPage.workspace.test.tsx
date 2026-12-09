import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import trail from "../../../docs/api/examples/audit-trail.json";
import summary from "../../../docs/api/examples/incident-summary.json";
import type { UserRole } from "../api/contracts";
import { jsonResponse, mockFetch } from "../test/fetch";
import { AuditTrailPage } from "./AuditTrailPage";

// The audit trail inside the investigation workspace (SOC UI phase 5).
const ID = summary.incident.incident_id;

function serve(role: UserRole, status = summary.incident.status) {
  const fetchMock = mockFetch();
  fetchMock.mockImplementation(async (url) => {
    const path = String(url);
    if (path === "/api/me") return jsonResponse({ user: "dev", role });
    if (path === `/api/incidents/${ID}`) return jsonResponse({ ...summary, incident: { ...summary.incident, status } });
    if (path === `/api/incidents/${ID}/audit`) return jsonResponse(trail);
    return jsonResponse({ error: { code: "not_found", message: "No such incident." } }, 404);
  });
  return fetchMock;
}

function show() {
  render(
    <MemoryRouter initialEntries={[`/incidents/${ID}/audit`]}>
      <Routes>
        <Route path="/incidents/:incidentId/audit" element={<AuditTrailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("AuditTrailPage in the workspace", () => {
  it("keeps the heading and the tabs for a role that may not view audit records, and reads no audit", async () => {
    const fetchMock = serve("soc_manager");
    show();
    expect(await screen.findByRole("note")).toHaveTextContent("can view audit records");
    expect(screen.getByRole("heading", { level: 1, name: `Audit trail of incident ${ID}` })).toBeInTheDocument();
    const tabs = screen.getByRole("navigation", { name: "Incident" });
    expect(within(tabs).getByRole("link", { name: "Audit trail" })).toHaveAttribute("aria-current", "page");
    expect(fetchMock.mock.calls.map(([url]) => String(url))).not.toContain(`/api/incidents/${ID}/audit`);
  });

  it("reads the incident once and links to an open decision", async () => {
    const fetchMock = serve("soc_analyst", "awaiting_human_decision");
    show();
    expect(await screen.findByRole("link", { name: "Pending decision" })).toBeInTheDocument();
    const reads = fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url === `/api/incidents/${ID}`);
    expect(reads).toHaveLength(1);
  });
});
