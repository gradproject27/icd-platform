import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { mockWebSocket } from "./test/fakeWebSocket";
import { HEALTH_OK, jsonResponse, mockFetch } from "./test/fetch";
import { answerConsole } from "./test/consoleApi";
import { answerIncidents, pathOf } from "./test/incidentApi";

const NOT_SIGNED_IN = () =>
  jsonResponse({ error: { code: "not_authenticated", message: "Sign in first." } }, 401);

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("routing", () => {
  let me: () => Response;
  const signedIn = (role: string, extra = {}) => () => jsonResponse({ user: "dana", role, ...extra });

  beforeEach(() => {
    me = signedIn("soc_analyst");
    // The decision page reads its response window and opens a socket; no window here. The
    // incident list gets an empty list.
    mockFetch().mockImplementation(async (url, init) => {
      const path = String(url);
      if (path.startsWith("/api/response-windows/")) return jsonResponse({ detail: "no response window" }, 404);
      if (path === "/api/me") return me();
      const incidents = answerIncidents(url, []);
      if (incidents) return incidents;
      if (path.startsWith("/api/incidents/")) {
        return jsonResponse({ error: { code: "not_found", message: "No incident with ID inc-1 exists." } }, 404);
      }
      return answerConsole(url, init) ?? jsonResponse(HEALTH_OK);
    });
    mockWebSocket();
  });

  it("redirects / to the Overview page (decision D2)", async () => {
    renderAt("/");

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    await screen.findByText("API online");
  });

  it("shows the empty state on /incidents", async () => {
    renderAt("/incidents");

    expect(await screen.findByText("No incidents yet. Upload a log file to start.")).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    await screen.findByText("API online");
  });

  it("renders /login without the layout navigation", async () => {
    me = () => NOT_SIGNED_IN();
    renderAt("/login");

    expect(await screen.findByRole("heading", { name: "Sign in to ICD" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });

  it("shows the not-found page for an unknown path", async () => {
    renderAt("/no-such-page");

    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    await screen.findByText("API online");
  });

  it("routes to the decision page, which reports an unknown incident as not found", async () => {
    renderAt("/incidents/inc-1/decision");

    expect(await screen.findByRole("heading", { name: "Pending decision for incident inc-1" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("No incident with ID inc-1 exists.");
    expect(screen.getByRole("link", { name: "Back to incident" })).toHaveAttribute("href", "/incidents/inc-1");
    await screen.findByText("API online");
  });

  it("sends a signed-out visitor to the login, and back to the page after signing in", async () => {
    me = () => NOT_SIGNED_IN();
    const fetchMock = vi.mocked(fetch);
    const answer = fetchMock.getMockImplementation()!;
    let accept = false;
    fetchMock.mockImplementation(async (url, init) => {
      if (pathOf(url) !== "/api/auth/login") return answer(url, init);
      if (accept) return signedIn("soc_analyst")();
      return jsonResponse({ error: { code: "login_failed", message: "Invalid username or password." } }, 401);
    });
    renderAt("/incidents?level=high");

    fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "dana" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong horse" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password.");
    expect(screen.getByLabelText("Password")).toHaveValue("");

    accept = true;
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "right horse" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByLabelText("Risk level")).toHaveValue("high");
    await screen.findByText("API online");
  });

  it("opens only the password page while the first password is not changed", async () => {
    me = signedIn("soc_analyst", { must_change_password: true });
    renderAt("/incidents");
    expect(await screen.findByRole("heading", { name: "Choose your own password" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    expect(vi.mocked(fetch).mock.calls.map(([url]) => pathOf(url))).toEqual(["/api/me"]);
  });

  it("returns to the login when the session ends while a page is open", async () => {
    const fetchMock = vi.mocked(fetch);
    const answer = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (url, init) =>
      pathOf(url) === "/api/notifications" ? NOT_SIGNED_IN() : answer(url, init),
    );
    renderAt("/incidents");
    expect(await screen.findByRole("heading", { name: "Sign in to ICD" })).toBeInTheDocument();
  });

  it("signs out on the server", async () => {
    renderAt("/incidents");
    fireEvent.click(await screen.findByTitle("Your account"));
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("heading", { name: "Sign in to ICD" })).toBeInTheDocument();
    expect(vi.mocked(fetch)).toHaveBeenCalledWith("/api/auth/logout", expect.objectContaining({ method: "POST" }));
  });

  it("does not call a failed session check signed out", async () => {
    me = () => jsonResponse({ error: { code: "internal_error", message: "Down." } }, 500);
    renderAt("/incidents");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not check who is signed in");
    me = signedIn("soc_analyst");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Incidents" })).toBeInTheDocument();
    await screen.findByText("API online");
  });

  it("shows the Platform Administrator no incidents, and asks for none", async () => {
    me = signedIn("system_administrator");
    renderAt("/incidents");
    expect(await screen.findByRole("note")).toHaveTextContent(/can view incidents\. You are signed in as Platform Administrator/);
    const paths = vi.mocked(fetch).mock.calls.map(([url]) => pathOf(url));
    expect(paths.filter((path) => /incident|notification|entity/.test(path))).toEqual([]);
    expect(screen.queryByRole("link", { name: "Investigation Queue" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Users" })).toBeInTheDocument();
    await screen.findByText("API online");
  });
});
