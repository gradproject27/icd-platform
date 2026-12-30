import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import assetPage from "../../../docs/api/examples/asset-page.json";
import overview from "../../../docs/api/examples/business-overview.json";
import auditPage from "../../../docs/api/examples/audit-page.json";
import verification from "../../../docs/api/examples/audit-verification.json";
import users from "../../../docs/api/examples/user-list.json";
import type { UserRole } from "../api/contracts";
import { SessionProvider } from "../auth/SessionProvider";
import { jsonResponse, mockFetch } from "../test/fetch";
import { pathOf } from "../test/incidentApi";
import { AssetsPage } from "./AssetsPage";
import { AuditLogPage } from "./AuditLogPage";
import { UsersPage } from "./UsersPage";

// Test data: the API examples, checked against the backend's shapes by its own tests.

type Answers = Record<string, (init: RequestInit | undefined, url: string) => Response>;

function open(page: React.ReactNode, role: UserRole, answers: Answers) {
  const fetchMock = mockFetch();
  fetchMock.mockImplementation(async (url, init) => {
    if (pathOf(url) === "/api/me") return jsonResponse({ user: "admin.one", role });
    const answer = answers[`${init?.method ?? "GET"} ${pathOf(url)}`];
    return answer ? answer(init, String(url)) : jsonResponse({ error: { code: "not_found", message: "Not here." } }, 404);
  });
  render(
    <MemoryRouter>
      <SessionProvider>{page}</SessionProvider>
    </MemoryRouter>,
  );
  /** The JSON body of the last call with this method. */
  return (method: string) => {
    const call = fetchMock.mock.calls.filter(([, init]) => init?.method === method).at(-1);
    return JSON.parse(String(call?.[1]?.body)) as Record<string, unknown>;
  };
}

const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("AssetsPage", () => {
  const web = assetPage.items[0]!;
  const list = {
    "GET /api/assets": () => jsonResponse(assetPage),
    "GET /api/business-profile": () => jsonResponse(overview),
  };

  it("shows the company, its services and what is still to do", async () => {
    open(<AssetsPage />, "soc_analyst", list);
    expect(await screen.findByRole("heading", { name: "Demo Shop" })).toBeInTheDocument();
    expect(within(screen.getByRole("table", { name: "Services" })).getByRole("row", { name: /Store and orders/ })).toHaveTextContent("Very high");
    expect(screen.getByText(/Waiting for the Risk Owner/).closest("li")).toHaveTextContent("web-01");
    expect(await screen.findByText("High, waiting for the Risk Owner")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /company|Confirm/ })).not.toBeInTheDocument();
  });

  it("lets only the Risk Owner confirm an impact, with a reason", async () => {
    const sent = open(<AssetsPage />, "risk_owner", { ...list, "POST /api/assets/web-01/confirmation": () => jsonResponse(web) });
    fireEvent.click(await screen.findByRole("button", { name: "Confirm the impact of web-01" }));
    expect(screen.getByText("High impact, tier 2.")).toBeInTheDocument();
    type("Why is this right?", "The shop stops without it");
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("The impact of web-01 is confirmed.")).toBeInTheDocument();
    expect(sent("POST")).toEqual({ version: web.version, note: "The shop stops without it" });
  });

  it("does not offer the confirmation to an administrator", async () => {
    open(<AssetsPage />, "system_administrator", list);
    expect(await screen.findByRole("button", { name: "Edit web-01" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Confirm the impact/ })).not.toBeInTheDocument();
  });

  it("describes the company", async () => {
    const sent = open(<AssetsPage />, "risk_owner", { ...list, "PUT /api/business-profile/company": () => jsonResponse(overview.company) });
    fireEvent.click(await screen.findByRole("button", { name: "Edit the company" }));
    type("Company name", "New Shop");
    fireEvent.click(screen.getByRole("button", { name: "Save the company" }));
    expect(await screen.findByText("The company is saved.")).toBeInTheDocument();
    expect(sent("PUT")).toEqual({ name: "New Shop", sector: "E-commerce", size: "medium" });
  });

  it("sends the business profile, and takes it away only when asked", async () => {
    const sent = open(<AssetsPage />, "risk_owner", { ...list, "PUT /api/assets/web-01": () => jsonResponse(web) });
    fireEvent.click(await screen.findByRole("button", { name: "Edit web-01" }));
    type("Maximum downtime, MTD (minutes)", "100");
    type("Needs these assets", "shop-db-01, login-01");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(/web-01 saved/);
    expect(sent("PUT").profile).toEqual({ ...web.profile, max_downtime_minutes: 100, depends_on: ["shop-db-01", "login-01"] });
    expect(sent("PUT")).not.toHaveProperty("rating");

    fireEvent.click(await screen.findByRole("button", { name: "Edit web-01" }));
    fireEvent.click(screen.getByLabelText(/Has a business/));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent("PUT").profile).toBeNull());
  });

  it("shows the register read-only to a Security Analyst", async () => {
    open(<AssetsPage />, "soc_analyst", list);
    const row = (await screen.findByRole("rowheader", { name: "web-01" })).closest("tr")!;
    expect(row).toHaveTextContent("web-01, 10.10.1.21");
    expect(within(row).getByRole("button", { name: "History of web-01" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Edit|Add an asset/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("CSV file")).not.toBeInTheDocument();
  });

  it("saves an edit against the version it read, and ends a name that was taken out", async () => {
    const sent = open(<AssetsPage />, "risk_owner", { ...list, "PUT /api/assets/web-01": () => jsonResponse(web) });
    fireEvent.click(await screen.findByRole("button", { name: "Edit web-01" }));
    type("Criticality tier", "1");
    type("Fixed addresses", "10.10.1.22");
    fireEvent.click(screen.getByLabelText(/^Protected/));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText(/web-01 saved/)).toBeInTheDocument();
    const body = sent("PUT");
    expect(body).toMatchObject({ version: web.version, criticality_tier: 1, protected: true, owner: web.owner });
    expect(body).not.toHaveProperty("asset_id");
    expect(body.identifiers).toEqual([
      web.identifiers[0],
      { kind: "ip", value: "10.10.1.22", fixed: true },
      { ...web.identifiers[1], valid_to: expect.any(String) as string },
    ]);
  });

  it("keeps the form and says why when the server refuses", async () => {
    open(<AssetsPage />, "risk_owner", {
      ...list,
      "PUT /api/assets/web-01": () =>
        jsonResponse({ error: { code: "conflict", message: "Asset web-01 is at version 3, not 2." } }, 409),
    });
    fireEvent.click(await screen.findByRole("button", { name: "Edit web-01" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Asset web-01 is at version 3, not 2.");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("checks a CSV file first and imports only when asked", async () => {
    const calls: string[] = [];
    let problems: { line: number; message: string }[] = [{ line: 3, message: "criticality_tier must be 1 to 4" }];
    open(<AssetsPage />, "system_administrator", {
      ...list,
      "POST /api/assets/import": (_init, url) => {
        calls.push(url);
        const applied = url.endsWith("dry_run=false");
        return jsonResponse({ applied, created: 2, updated: 0, unchanged: 1, problems });
      },
    });
    const input = await screen.findByLabelText("CSV file");
    const file = new File(["asset_id"], "assets.csv", { type: "text/csv" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(await screen.findByText("Line 3: criticality_tier must be 1 to 4")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Import now" })).not.toBeInTheDocument();

    problems = [];
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(await screen.findByRole("button", { name: "Import now" }));
    expect(await screen.findByText("Imported: 2 new, 0 changed, 1 unchanged.")).toBeInTheDocument();
    expect(calls.map((url) => url.split("?")[1])).toEqual(["dry_run=true", "dry_run=true", "dry_run=false"]);
  });
});

describe("AuditLogPage", () => {
  const list = { "GET /api/audit/records": () => jsonResponse(auditPage) };

  it("lists the records and says the trail is intact", async () => {
    open(<AuditLogPage />, "auditor", { ...list, "GET /api/audit/verification": () => jsonResponse(verification) });
    const table = await screen.findByRole("table", { name: "Audit records" });
    expect(within(table).getAllByRole("row")).toHaveLength(auditPage.items.length + 1);
    fireEvent.click(screen.getByRole("button", { name: "Check now" }));
    expect(await screen.findByText("Intact.")).toBeInTheDocument();
  });

  it("raises an alert with the problems when it is not", async () => {
    open(<AuditLogPage />, "auditor", {
      ...list,
      "GET /api/audit/verification": () =>
        jsonResponse({ ...verification, intact: false, problems: ["record 3 was changed"] }),
    });
    fireEvent.click(await screen.findByRole("button", { name: "Check now" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Not intact.");
    expect(alert).toHaveTextContent("record 3 was changed");
  });

  it("asks the server for the next page and for one actor", async () => {
    const urls: string[] = [];
    open(<AuditLogPage />, "auditor", {
      "GET /api/audit/records": (_init, url) => {
        urls.push(url.split("?")[1]!);
        return jsonResponse({ ...auditPage, next_before: 41 });
      },
    });
    fireEvent.click(await screen.findByRole("button", { name: "Older" }));
    await waitFor(() => expect(urls.at(-1)).toBe("limit=100&before=41"));
    type("Actor", "dana");
    fireEvent.click(screen.getByRole("button", { name: "Show" }));
    await waitFor(() => expect(urls.at(-1)).toBe("limit=100&actor=dana"));
  });
});

describe("UsersPage", () => {
  const list = {
    "GET /api/users": () => jsonResponse({ items: [...users.items, { ...users.items[0]!, username: "admin.one", role: "system_administrator" }] }),
  };

  it("creates an account with one of the five roles", async () => {
    const sent = open(<UsersPage />, "system_administrator", { ...list, "POST /api/users": () => jsonResponse(users.items[0], 201) });
    await screen.findByRole("table", { name: "Accounts" });
    expect(within(screen.getByLabelText("Role")).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Security Analyst",
      "Security Manager",
      "Risk Owner",
      "Auditor",
      "Platform Administrator",
    ]);
    type("Username", "omar");
    type("Role", "auditor");
    type("First password", "a long first phrase");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText(/Account omar created/)).toBeInTheDocument();
    expect(sent("POST")).toEqual({ username: "omar", role: "auditor", password: "a long first phrase" });
    expect(screen.getByLabelText("First password")).toHaveValue("");
  });

  it("changes others but not the own account, and shows a refusal", async () => {
    const patch = vi.fn(() => jsonResponse({ error: { code: "conflict", message: "Refused by the server." } }, 409));
    const sent = open(<UsersPage />, "system_administrator", { ...list, "PATCH /api/users/analyst.one": patch });
    const own = (await screen.findByRole("rowheader", { name: "admin.one" })).closest("tr")!;
    expect(within(own).queryByRole("button")).not.toBeInTheDocument();
    expect(within(own).queryByRole("combobox")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Disable analyst.one" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Refused by the server.");
    expect(sent("PATCH")).toEqual({ disabled: true });
  });
});
