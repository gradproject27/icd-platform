import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, it } from "vitest";
import evidence from "../../../docs/api/examples/confidence-evidence.json";
import eventList from "../../../docs/api/examples/incident-event-list.json";
import summary from "../../../docs/api/examples/incident-summary.json";
import type { IncidentStatus, UserRole } from "../api/contracts";
import { jsonResponse, mockFetch } from "../test/fetch";
import { answerSoc } from "../test/socApi";
import { pathOf } from "../test/incidentApi";
import { IncidentDetailPage } from "./IncidentDetailPage";

const ID = summary.incident.incident_id;
const BASE = `/api/incidents/${ID}`;
const EVENTS = Array.from({ length: 230 }, (_, n) => ({
  ...eventList.items[0]!,
  event: { ...eventList.items[0]!.event, event_id: `ev-${n}` },
}));

function show({ role = "soc_analyst" as UserRole, status = "resolved" as IncidentStatus, path = `/incidents/${ID}` } = {}) {
  let now = status;
  const fetchMock = mockFetch();
  fetchMock.mockImplementation(async (url, init) => {
    const soc = answerSoc(url);
    if (soc) return soc;
    const { searchParams } = new URL(String(url), "http://icd.test");
    const answer = () => jsonResponse({ ...summary, incident: { ...summary.incident, status: now } });
    switch (pathOf(url)) {
      case "/api/me":
        return jsonResponse({ user: "dana", role });
      case BASE:
        return answer();
      case `${BASE}/close`:
        expect(JSON.parse(String(init?.body))).toEqual({ comment: "Password reset, no data left.", verdict: "true_positive" });
        now = "closed";
        return answer();
      case `${BASE}/evaluation`:
        return jsonResponse(evidence);
      case `${BASE}/events`: {
        const [limit, offset] = [Number(searchParams.get("limit") ?? 1000), Number(searchParams.get("offset") ?? 0)];
        return jsonResponse({ items: EVENTS.slice(offset, offset + limit), total: EVENTS.length, limit, offset });
      }
      default:
        return jsonResponse({ error: { code: "report_not_available", message: "None." } }, 404);
    }
  });
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/incidents/:incidentId" element={<IncidentDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

const shownEvents = () => screen.getByRole("list", { name: "Event timeline" }).children.length;

it("explains the asset and the confidence apart from the risk", async () => {
  show();
  expect(await screen.findByRole("region", { name: "Assets behind the impact" })).toHaveTextContent(
    "web-01: Registered as web-01, tier 2, Customer portal, owner Web team",
  );
  const box = screen.getByRole("region", { name: "How the confidence was reached" });
  expect(box).toHaveTextContent("84% means how far the evidence supports the AI report. It is not the likelihood of an attack");
  expect(box).toHaveTextContent("This kind of source never records: host name, user.");
  expect(box).toHaveTextContent("2 of them have no destination address.");
});

it("reads the events 100 at a time", async () => {
  show();
  expect(await screen.findByRole("heading", { name: "Related events (230)" })).toBeInTheDocument();
  expect(shownEvents()).toBe(100);
  fireEvent.click(screen.getByRole("button", { name: "Show 100 more" }));
  fireEvent.click(await screen.findByRole("button", { name: "Show 30 more" }));
  await screen.findByText(/ev-229/);
  expect(shownEvents()).toBe(230);
});

it("has a cited event on the page even when it is far down the list", async () => {
  show({ path: `/incidents/${ID}#event-ev-205` });
  expect(await screen.findByLabelText("Cited event")).toBeInTheDocument();
});

it("closes a resolved incident with a comment and a verdict", async () => {
  show();
  fireEvent.change(await screen.findByLabelText("What was found, and what was done"), {
    target: { value: " Password reset, no data left. " },
  });
  fireEvent.change(screen.getByLabelText("What it turned out to be", { selector: ".box:not(.case) select" }), {
    target: { value: "true_positive" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Close incident" }));
  expect(await screen.findByText("Closed")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Close incident" })).not.toBeInTheDocument();
});

it("offers the Risk Owner neither closing nor the raw records", async () => {
  show({ role: "risk_owner" });
  await screen.findByRole("list", { name: "Event timeline" });
  await screen.findByRole("region", { name: "Assets behind the impact" });
  expect(screen.queryByRole("button", { name: "Close incident" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Show original record" })).not.toBeInTheDocument();
});
