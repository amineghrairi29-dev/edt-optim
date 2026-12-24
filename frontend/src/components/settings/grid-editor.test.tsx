import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { TimeGrid } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";

import { GridEditor } from "./grid-editor";

const GRID: TimeGrid = {
  days: ["MON", "SAT"],
  periods: [
    { start: "08:00", end: "09:30", starts_block: true },
    { start: "13:30", end: "15:00", starts_block: true },
  ],
  closed: [{ day: "SAT", period: 1 }],
};

function show() {
  const api = mockApi([{ method: "PUT", path: "/establishments/E1/grid", body: GRID }]);
  renderWithProviders(<GridEditor establishmentId="E1" grid={GRID} />);
  return api;
}

describe("grid editor", () => {
  it("shows the closed slots and saves the ones clicked", async () => {
    const user = userEvent.setup();
    const { calls } = show();

    const closed = screen.getByRole("group", { name: "Créneaux fermés" });
    const buttons = Array.from(closed.querySelectorAll("button"));
    expect(buttons.map((b) => b.dataset.state)).toEqual(["free", "free", "free", "unavailable"]);

    await user.click(buttons[1]!); // SAT 08:00
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls.at(-1)?.method).toBe("PUT"));
    expect((calls.at(-1)?.body as TimeGrid).closed).toEqual([
      { day: "SAT", period: 1 },
      { day: "SAT", period: 0 },
    ]);
  });

  it("drops the closed slots of a day no longer worked", async () => {
    const user = userEvent.setup();
    const { calls } = show();

    await user.click(screen.getByRole("checkbox", { name: "Samedi" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls.at(-1)?.method).toBe("PUT"));
    const body = calls.at(-1)?.body as TimeGrid;
    expect(body.days).toEqual(["MON"]);
    expect(body.closed).toEqual([]);
  });
});
