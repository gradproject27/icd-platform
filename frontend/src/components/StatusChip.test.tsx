import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusChip } from "./StatusChip";

describe("StatusChip", () => {
  it("names the state", () => {
    render(
      <>
        <StatusChip status="new" />
        <StatusChip status="response_in_progress" />
      </>,
    );

    expect(screen.getByText("New")).toBeInTheDocument();
    expect(screen.getByText("Response in Progress")).toBeInTheDocument();
  });
});
