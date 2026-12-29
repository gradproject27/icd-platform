import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import example from "../../../docs/api/examples/incident-summary.json";
import type { IncidentSummary } from "../api/proposed";
import { Continuation } from "./Continuation";

const show = (change: Partial<IncidentSummary>) =>
  render(
    <MemoryRouter>
      <Continuation summary={{ ...(example as unknown as IncidentSummary), ...change }} />
    </MemoryRouter>,
  );

it("says nothing about an incident that stands alone", () => {
  expect(show({}).container).toBeEmptyDOMElement();
});

it.each([
  ["decided", "A person had already decided"],
  ["size_cap", "reached the largest size"],
] as const)("links the incident before it and says why it is a new one (%s)", (reason, text) => {
  show({ continues: { incident_id: "inc-before", reason } });
  expect(screen.getByRole("link", { name: "inc-before" })).toHaveAttribute("href", "/incidents/inc-before");
  expect(screen.getByRole("note")).toHaveTextContent(text);
});

it("links every incident that goes on after it", () => {
  show({ continued_by: ["inc-two", "inc-three"] });
  expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual(["inc-two", "inc-three"]);
});
