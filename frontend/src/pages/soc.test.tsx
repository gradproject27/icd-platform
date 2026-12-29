import { fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";
import alertDetail from "../../../docs/api/examples/alert-detail.json";
import alertList from "../../../docs/api/examples/alert-list.json";
import exportCheck from "../../../docs/api/examples/export-check.json";
import counts from "../../../docs/api/examples/incident-counts.json";
import incidentList from "../../../docs/api/examples/incident-list.json";
import preview from "../../../docs/api/examples/response-preview.json";
import actionList from "../../../docs/api/examples/response-action-list.json";
import rules from "../../../docs/api/examples/rule-catalogue.json";
import type { Alert, ResponsePreview } from "../api/c1";
import { CasePanel } from "../incidents/CasePanel";
import { AttackStory } from "../incidents/AttackStory";
import { ResponseDryRun } from "../incidents/ResponseDryRun";
import { answerConsole } from "../test/consoleApi";
import { jsonResponse, mockFetch } from "../test/fetch";
import { pathOf } from "../test/incidentApi";
import { answerSoc, caseFile } from "../test/socApi";
import { AiAnalysisPage } from "./AiAnalysisPage";
import { AlertDetailPage } from "./AlertDetailPage";
import { AlertsPage } from "./AlertsPage";
import { AuditLogPage } from "./AuditLogPage";
import { CasesPage } from "./CasesPage";
import { ResponseCenterPage } from "./ResponseCenterPage";
import { RulesPage } from "./RulesPage";

// The pages around alerts, cases and responses, on the backend's own example answers.

type Answer = (url: string, init?: RequestInit) => Response | null | undefined;

function serve(answer: Answer, role = "soc_analyst") {
  const fetchMock = mockFetch();
  fetchMock.mockImplementation(async (url, init) => {
    if (pathOf(url) === "/api/me") return jsonResponse({ user: "dana", role });
    return answer(String(url), init) ?? jsonResponse({ error: { code: "not_found", message: "Not in this test." } }, 404);
  });
  return fetchMock;
}

const show = (element: ReactElement, path = "/", pattern = "*") =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={pattern} element={element} />
      </Routes>
    </MemoryRouter>,
  );

const sent = (fetchMock: ReturnType<typeof mockFetch>, method: string) => {
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === method)!;
  return [pathOf(call[0]), JSON.parse(String(call[1]!.body))] as const;
};

describe("alerts", () => {
  it("lists them with severity, source and incident, and asks the API for the filters", async () => {
    const fetchMock = serve((url) => (pathOf(url) === "/api/alerts" ? jsonResponse(alertList) : null));
    show(<AlertsPage />, "/alerts?severity=nonsense");
    const first = alertList.items[0]!;
    const row = (await screen.findByRole("link", { name: first.title })).closest("tr")!;
    expect(within(row).getByText("High")).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: first.incident_id })).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("group", { name: "Severity" })).getByRole("button", { name: /^High/ }));
    await screen.findByRole("table");
    // A value that is not a severity is ignored, not sent on.
    expect(String(fetchMock.mock.calls.find(([url]) => pathOf(url) === "/api/alerts")![0])).not.toContain("nonsense");
    const asked = fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => pathOf(url) === "/api/alerts");
    expect(asked.some((url) => url.includes("severity=high") && url.includes("limit=50"))).toBe(true);
  });

  it("tells an empty list from one that could not be loaded", async () => {
    let broken = true;
    serve((url) =>
      pathOf(url) !== "/api/alerts"
        ? null
        : broken
          ? jsonResponse({ error: { code: "internal_error", message: "Down." } }, 500)
          : jsonResponse({ items: [], total: 0, limit: 50, offset: 0 }),
    );
    show(<AlertsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load the alerts. Down.");
    broken = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText(/^No alerts yet\./)).toBeInTheDocument();
  });

  it("explains one alert: why, what to do, its log lines", async () => {
    serve((url) => (pathOf(url).startsWith("/api/alerts/") ? jsonResponse(alertDetail) : null));
    show(<AlertDetailPage />, `/alerts/${alertDetail.alert.alert_id}`, "/alerts/:alertId");
    expect(await screen.findByRole("heading", { name: alertDetail.alert.title })).toBeInTheDocument();
    expect(screen.getByText(alertDetail.guidance.advice)).toBeInTheDocument();
    const events = within(screen.getByRole("table", { name: "Events of the alert" }));
    expect(events.getAllByRole("row")).toHaveLength(alertDetail.events.length + 1);
    expect(events.getByText("Raised the alert")).toBeInTheDocument();
  });

  it("says that dataset labels are not detections of ICD", async () => {
    serve((url) => answerSoc(url));
    show(<AttackStory incidentId="inc-1" labelled />);
    expect(await screen.findByText(/ICD's rules did not detect them/)).toBeInTheDocument();
  });

  it("draws the alerts of an incident in time order", async () => {
    serve((url) => answerSoc(url, { alerts: alertList.items as Alert[] }));
    show(<AttackStory incidentId="inc-1" labelled={false} />);
    const links = await screen.findAllByRole("link");
    const inOrder = [...alertList.items].sort((a, b) => Date.parse(a.first_event_at) - Date.parse(b.first_event_at));
    expect(links.map((link) => link.textContent)).toEqual(inOrder.map((alert) => alert.title));
  });

  it("lists what the rules can detect", async () => {
    serve((url) => answerConsole(url));
    show(<RulesPage />);
    for (const rule of rules.items) expect(await screen.findByRole("link", { name: rule.title })).toBeInTheDocument();
  });
});

describe("the case of an incident", () => {
  const panel = <CasePanel incidentId="inc-1" status="awaiting_human_decision" onChanged={() => {}} />;

  it("assigns it, telling the server which owner was on the page", async () => {
    const fetchMock = serve((url, init) =>
      init?.method === "PUT" ? jsonResponse(caseFile("inc-1", { assignee: "dana" })) : answerSoc(url),
    );
    show(panel);
    fireEvent.click(await screen.findByRole("button", { name: "Assign to me" }));
    expect(await screen.findByDisplayValue("dana (you)")).toBeInTheDocument();
    expect(sent(fetchMock, "PUT")).toEqual(["/api/incidents/inc-1/case/assignee", { assignee: "dana", expected: null }]);
  });

  it("shows who was faster when somebody else took it first", async () => {
    let owner: string | null = null;
    serve((url, init) => {
      if (init?.method !== "PUT") return answerSoc(url, { file: { assignee: owner } });
      owner = "omar";
      return jsonResponse({ error: { code: "conflict", message: "omar owns this case now." } }, 409);
    });
    show(panel);
    fireEvent.click(await screen.findByRole("button", { name: "Assign to me" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The owner was not changed. omar owns this case now.");
    expect(await screen.findByDisplayValue("omar")).toBeInTheDocument();
  });

  it("keeps the text of a note that was not saved, and shows markup as plain text", async () => {
    const note = { note_id: 1, author: "omar", author_role: "soc_analyst" as const, created_at: "2026-01-01T00:00:00Z" };
    serve((url, init) =>
      init?.method === "POST"
        ? jsonResponse({ error: { code: "internal_error", message: "Down." } }, 500)
        : answerSoc(url, { file: { notes: [{ ...note, body: "<b>bold</b>" }] } }),
    );
    show(panel);
    expect(await screen.findByText("<b>bold</b>")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Add a note"), { target: { value: "Called the owner." } });
    fireEvent.click(screen.getByRole("button", { name: "Save the note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The note was not saved. Down.");
    expect(screen.getByLabelText("Add a note")).toHaveValue("Called the owner.");
  });

  it("offers no change to a role that may only read", async () => {
    serve((url) => answerSoc(url), "auditor");
    show(panel);
    expect(await screen.findByText("No notes yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("lists nobody's incidents and takes one", async () => {
    const id = incidentList.items[0]!.incident.incident_id;
    const fetchMock = serve((url, init) =>
      init?.method === "PUT" ? jsonResponse(caseFile(id, { assignee: "dana" })) : pathOf(url) === "/api/incidents" ? jsonResponse(incidentList) : null,
    );
    show(<CasesPage />, "/cases");
    fireEvent.click(await screen.findByRole("button", { name: `Assign ${id} to me` }));
    expect(await screen.findByText(`${id} is yours.`)).toBeInTheDocument();
    const list = fetchMock.mock.calls.map(([url]) => String(url)).find((url) => url.startsWith("/api/incidents?"))!;
    expect(list).toContain("owner=nobody");
    expect(list).toContain("open_only=true");
  });
});

describe("responses, analyses and the report check", () => {
  it("shows what each response would do and that a person must decide", async () => {
    serve((url) => answerSoc(url, { preview: preview as ResponsePreview }));
    show(<ResponseDryRun incidentId="inc-1" refreshKey="" />);
    expect(await screen.findByText("A person must decide.")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Dry run of the scenarios" })).toHaveTextContent("Recommended");
  });

  it("marks every action as simulated", async () => {
    serve((url) => {
      const path = pathOf(url);
      if (path === "/api/response-actions") return jsonResponse(actionList);
      if (path === "/api/containments") return jsonResponse({ items: [] });
      return path === "/api/incidents" ? jsonResponse({ items: [], total: 0, limit: 1, offset: 0 }) : null;
    });
    show(<ResponseCenterPage />);
    expect(await screen.findByRole("table")).toHaveTextContent("Simulated, succeeded");
    expect(await screen.findByText("No incident waits for a decision.")).toBeInTheDocument();
    expect(await screen.findByText("No simulated block is in force.")).toBeInTheDocument();
  });

  it("counts the analyses and lists the ones in one state", async () => {
    const fetchMock = serve((url) => {
      const path = pathOf(url);
      return path === "/api/incident-counts" ? jsonResponse(counts) : path === "/api/incidents" ? jsonResponse(incidentList) : null;
    });
    show(<AiAnalysisPage />, "/ai-analysis?status=failed");
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("analysis_status=failed"))).toBe(true);
  });

  it("compares only the fingerprint of a report file", async () => {
    let known = true;
    const fetchMock = serve((url) => {
      const path = pathOf(url);
      if (path.startsWith("/api/audit/exports/")) return jsonResponse(known ? exportCheck : { known: false, record: null });
      return path === "/api/audit" ? jsonResponse({ items: [], next_before: null }) : null;
    }, "auditor");
    show(<AuditLogPage />);
    const choose = () =>
      fireEvent.change(screen.getByLabelText("Report file (JSON)"), { target: { files: [new File(["abc"], "r.json")] } });
    choose();
    expect(await screen.findByText("Genuine.")).toBeInTheDocument();
    // SHA-256 of "abc" (FIPS 180-2 example).
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toContain(
      "/api/audit/exports/ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
    known = false;
    choose();
    expect(await screen.findByText("Not known.")).toBeInTheDocument();
  });
});
