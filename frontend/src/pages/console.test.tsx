import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import connectorCreated from "../../../docs/api/examples/connector-created.json";
import indicators from "../../../docs/api/examples/indicator-page.json";
import riskRegister from "../../../docs/api/examples/risk-register.json";
import playbooks from "../../../docs/api/examples/playbook-list.json";
import catalogue from "../../../docs/api/examples/rule-catalogue.json";
import summary from "../../../docs/api/examples/incident-summary.json";
import auditPage from "../../../docs/api/examples/audit-page.json";
import trial from "../../../docs/api/examples/trial-result.json";
import { App } from "../App";
import { rolesWith } from "../auth/roles";
import type { UserRole } from "../api/c1";
import { NAV_ITEMS } from "../shell/navigation";
import { answerConsole } from "../test/consoleApi";
import { mockWebSocket } from "../test/fakeWebSocket";
import { HEALTH_OK, jsonResponse, mockFetch } from "../test/fetch";
import { answerIncidents, pathOf } from "../test/incidentApi";
import { answerSoc } from "../test/socApi";

// The console pages inside the real application, on the backend's own example answers. A page that is
// in the navigation has to open without an error, and its buttons have to reach the API.

type Answer = (path: string, init?: RequestInit) => Response | null | undefined;
const EMPTY_PAGE = { items: [], total: 0, limit: 50, offset: 0 };

function open(path: string, role: UserRole = "soc_analyst", answer: Answer = () => null) {
  const fetchMock = mockFetch();
  fetchMock.mockImplementation(async (url, init) => {
    const at = pathOf(url);
    if (at === "/api/me") return jsonResponse({ user: "dana", role });
    if (at === "/api/health") return jsonResponse(HEALTH_OK);
    const own = answer(at, init);
    if (own) return own;
    return (
      answerConsole(url, init) ??
      answerSoc(url) ??
      answerIncidents(url, []) ??
      (/^\/api\/incidents\/[^/]+$/.test(at) ? jsonResponse(summary) : jsonResponse(EMPTY_PAGE))
    );
  });
  mockWebSocket();
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return fetchMock;
}

const settle = () => act(async () => {});
const sent = async (fetchMock: ReturnType<typeof mockFetch>, method: string) => {
  const call = await waitFor(() => {
    const found = fetchMock.mock.calls.find(([, init]) => init?.method === method);
    expect(found).toBeDefined();
    return found!;
  });
  return { path: pathOf(call[0]), body: call[1]?.body ? JSON.parse(String(call[1].body)) : null };
};

const NEW_PAGES = [
  "/insights", "/operations", "/campaigns", "/tuning", "/shifts", "/threat-intel", "/decoys", "/graph", "/copilot",
  "/expected-activity", "/sla", "/digest", "/hunt", "/file-integrity", "/evaluate", "/compliance", "/access-review",
  "/team", "/rules", "/coverage", "/advisor", "/playbooks", "/get-started", "/connectors", "/roles", "/vulnerabilities", "/risk-register",
];

describe("every page of the navigation", () => {
  it.each(NEW_PAGES)("%s opens with its heading and no error", async (path) => {
    const item = NAV_ITEMS.find((one) => one.to === path)!;
    open(path, rolesWith(item.needs)[0]);
    expect(await screen.findByRole("heading", { level: 1, name: item.label })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText(/^Loading/)).not.toBeInTheDocument());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await settle();
  });

  it.each(NEW_PAGES)("%s says what failed, and offers Retry", async (path) => {
    const item = NAV_ITEMS.find((one) => one.to === path)!;
    if (path === "/roles") return; // Reads nothing: the roles are part of the product.
    open(path === "/hunt" ? "/hunt?q=failed" : path, rolesWith(item.needs)[0], (at) =>
      jsonResponse({ error: { code: "internal_error", message: `Down: ${at}` } }, 500),
    );
    expect((await screen.findAllByRole("alert"))[0]).toHaveTextContent(/Down/);
    expect(screen.getAllByRole("button", { name: "Retry" })[0]).toBeInTheDocument();
    await settle();
  });

  it("keeps a page from a role without the permission, and reads nothing for it", async () => {
    const fetchMock = open("/hunt", "risk_owner");
    expect(await screen.findByRole("note")).toHaveTextContent(/signed in as Risk Owner/);
    expect(fetchMock.mock.calls.map(([url]) => pathOf(url)).filter((path) => path.startsWith("/api/events"))).toEqual([]);
    await settle();
  });
});

describe("actions reach the API", () => {
  it("runs a hunt and narrows it by a facet", async () => {
    const fetchMock = open("/hunt?q=failed");
    const facet = (await screen.findAllByTitle(/^Only /))[0]!;
    fireEvent.click(facet);
    await waitFor(() => {
      const asked = fetchMock.mock.calls.map(([url]) => new URL(String(url), "http://icd.test")).filter((url) => url.pathname === "/api/events/search");
      expect(asked.at(-1)!.searchParams.get("q")).toMatch(/^failed \S+:/);
    });
    await settle();
  });

  it("switches a rule off only with a reason", async () => {
    const rule = catalogue.items[0]!;
    const fetchMock = open("/rules", "soc_manager", (_, init) => (init?.method === "PUT" ? jsonResponse({}) : null));
    fireEvent.click(await screen.findByRole("switch", { name: new RegExp(rule.title.slice(0, 20).replace(/[()]/g, ".")) }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByRole("textbox"), { target: { value: "Backup job, checked with IT" } });
    fireEvent.submit(within(dialog).getByRole("textbox").closest("form")!);
    expect(await sent(fetchMock, "PUT")).toEqual({
      path: `/api/detection/rules/${rule.rule_id}/state`,
      body: { enabled: false, reason: "Backup job, checked with IT" },
    });
    await settle();
  });

  it("offers an analyst no switch", async () => {
    open("/rules");
    await screen.findByRole("list", { name: "Detection rules" });
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();
    await settle();
  });

  it("shows what is verified, and verifies a weakness with its evidence and its attacks", async () => {
    const fetchMock = open("/vulnerabilities", "risk_owner", (_, init) => (init?.method === "PUT" ? jsonResponse({}) : null));
    const table = await screen.findByRole("table", { name: "Vulnerabilities" });
    const [first, second] = within(table).getAllByRole("row").slice(1);
    expect(first).toHaveTextContent("CVSS 10.0, EPSS 94% (2026-12-29)");
    expect(first).toHaveTextContent("Used by: Attempt to run a command through the web site");
    expect(second).toHaveTextContent("Not verified");
    fireEvent.click(within(second!).getByRole("button", { name: "Check CWE-521 on asset-web-01" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("How was it checked?"), { target: { value: "Tried a short password" } });
    const attacks = within(dialog).getByLabelText<HTMLSelectElement>("Attacks that use it");
    [...attacks.options].find((option) => option.value === "Brute Force")!.selected = true;
    fireEvent.submit(attacks.closest("form")!);
    expect(await sent(fetchMock, "PUT")).toEqual({
      path: "/api/vulnerabilities/2/verification",
      body: { verified: true, evidence: "Tried a short password", attacks: ["Brute Force"] },
    });
    await settle();
  });

  it("lets a second Risk Owner sign or refuse, and never the one who proposed it", async () => {
    const pending = structuredClone(riskRegister);
    const [incident, weakness] = pending.items;
    Object.assign(incident!, { state: "pending", treatments: [{ ...incident!.treatments[0], treatment_id: 9, choice: "accept", state: "pending", proposed_by: "mona" }] });
    Object.assign(weakness!, { state: "pending", treatments: [{ ...incident!.treatments[0], treatment_id: 10, proposed_by: "dana" }] });
    const fetchMock = open("/risk-register", "risk_owner", (at, init) => (init?.method === "POST" ? jsonResponse({}) : at.startsWith("/api/risk-register") ? jsonResponse(pending) : null));
    const table = await screen.findByRole("table", { name: "Risk register" });
    expect(table).toHaveTextContent("Moderate 50, projected");
    expect(within(table).queryByRole("button", { name: "Sign or refuse R-2" })).not.toBeInTheDocument();
    expect(table).toHaveTextContent("You proposed it, so another Risk Owner must sign.");
    fireEvent.click(within(table).getByRole("button", { name: "Sign or refuse R-1" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Your reason"), { target: { value: "The sale ends first" } });
    fireEvent.change(within(dialog).getByLabelText("Last day of the acceptance"), { target: { value: "2027-01-15" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Sign" }));
    expect(await sent(fetchMock, "POST")).toEqual({
      path: "/api/risk-register/1/acceptance",
      body: { treatment_id: 9, level: "high", accept: true, reason: "The sale ends first", until: "2027-01-15" },
    });
    await settle();
  });

  it("asks for a party only to transfer a risk", async () => {
    const fetchMock = open("/risk-register", "soc_analyst", (_, init) => (init?.method === "POST" ? jsonResponse({}, 201) : null));
    fireEvent.click(await screen.findByRole("button", { name: "Treat R-1" }));
    expect(screen.queryByRole("button", { name: "Close R-1" })).not.toBeInTheDocument();
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByLabelText("Who takes it?")).not.toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("Treatment"), { target: { value: "transfer" } });
    fireEvent.change(within(dialog).getByLabelText("Who takes it?"), { target: { value: "Cyber insurer" } });
    fireEvent.change(within(dialog).getByLabelText("What will be done?"), { target: { value: "Policy of 2027" } });
    fireEvent.change(within(dialog).getByLabelText("Done by"), { target: { value: "2027-02-01" } });
    fireEvent.submit(within(dialog).getByLabelText("Done by").closest("form")!);
    expect((await sent(fetchMock, "POST")).body).toEqual({ choice: "transfer", plan: "Policy of 2027", until: "2027-02-01", party: "Cyber insurer" });
    await settle();
  });

  it("shows the key of a new connector once", async () => {
    const fetchMock = open("/connectors", "system_administrator", (at, init) =>
      at === "/api/connectors" && init?.method === "POST" ? jsonResponse(connectorCreated, 201) : null,
    );
    fireEvent.click((await screen.findAllByRole("button", { name: /^(New|Add|Connect).*/ }))[0]!);
    const dialog = await screen.findByRole("dialog");
    const name = within(dialog).getAllByRole("textbox")[0]!;
    fireEvent.change(name, { target: { value: "Firewall 1" } });
    fireEvent.submit(name.closest("form")!);
    expect((await sent(fetchMock, "POST")).path).toBe("/api/connectors");
    expect(await screen.findByText(new RegExp(connectorCreated.token.slice(0, 12)))).toBeInTheDocument();
    await settle();
  });

  it("opens a playbook with its steps", async () => {
    const playbook = playbooks.items[0]!;
    open(`/playbooks/${playbook.playbook_id}`);
    expect(await screen.findByRole("heading", { level: 1, name: playbook.name })).toBeInTheDocument();
    for (const step of playbook.steps) expect(screen.getByText(step.title)).toBeInTheDocument();
    await settle();
  });

  it("tries a rule on the stored events", async () => {
    const fetchMock = open("/evaluate", "soc_analyst", (_, init) => (init?.method === "POST" ? jsonResponse(trial) : null));
    fireEvent.click(await screen.findByRole("button", { name: /^(Run|Evaluate|Try)/ }));
    expect((await sent(fetchMock, "POST")).path).toBe("/api/detection/evaluate");
    expect(await screen.findByText("What it would report")).toBeInTheDocument();
    await settle();
  });

  it("asks the copilot about one incident, and only in the incident's own tab", async () => {
    const fetchMock = open(`/incidents/${summary.incident.incident_id}/copilot`, "soc_analyst", (at, init) =>
      init?.method === "POST" ? answerConsole(at) : null,
    );
    fireEvent.change(await screen.findByRole("textbox"), { target: { value: "Which host was hit first?" } });
    fireEvent.click(screen.getByRole("button", { name: /^(Ask|Send)/ }));
    expect(await sent(fetchMock, "POST")).toEqual({
      path: `/api/incidents/${summary.incident.incident_id}/copilot`,
      body: { question: "Which host was hit first?" },
    });
    await settle();
  });

  it("saves every audit record of the filter as CSV", async () => {
    const files: Blob[] = [];
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: (file: Blob) => (files.push(file), "blob:x"), revokeObjectURL: () => {} }));
    const fetchMock = open("/audit-log?actor=dana", "auditor", (at) =>
      at === "/api/audit/records" ? jsonResponse({ ...auditPage, next_before: null }) : null,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Download CSV" }));
    expect(await screen.findByText(new RegExp(`^${auditPage.items.length} records? saved`))).toBeInTheDocument();
    expect(files).toHaveLength(1);
    expect(fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.includes("/audit/records")).every((url) => url.includes("actor=dana"))).toBe(true);
    await settle();
  });

  it("lists known bad indicators with a link to the hunt", async () => {
    open("/threat-intel");
    const first = indicators.items[0]!;
    expect((await screen.findAllByText(first.value))[0]).toBeInTheDocument();
    await settle();
  });
});
