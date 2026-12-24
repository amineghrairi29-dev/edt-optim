import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Instance } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, LIST, MINI, VALID, run } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

// Friday afternoon closed; L5#0 sits in the last period of Monday.
const INSTANCE: Instance = {
  ...MINI,
  grid: {
    ...MINI.grid,
    closed: [
      { day: "FRI", period: 2 },
      { day: "FRI", period: 3 },
    ],
  },
};
const DETAIL = run({
  objective_value: 3,
  best_bound: 3,
  score: {
    total: 3,
    weeks: 1,
    criteria: [{ criterion: "LATE_SLOT", weight: 3, count: 1, penalty: 3 }],
    penalties: [
      {
        criterion: "LATE_SLOT",
        message: "L5#0 is held in the last period of MON",
        lesson_id: "L5",
        day: "MON",
        period: 3,
        sessions: [{ lesson_id: "L5", session_index: 0 }],
      },
    ],
  },
});

function show() {
  const base = `/establishments/${E}/solves/${DETAIL.id}`;
  mockApi([
    { path: LIST, body: [DETAIL] },
    { path: base, body: DETAIL },
    { path: `${base}/instance`, body: INSTANCE },
    { path: `${base}/assignments`, body: VALID },
  ]);
  renderWithProviders(<TimetableScreen establishmentId={E} />);
}

describe("closed slots and the late-slot criterion", () => {
  it("marks closed cells in words, not by colour alone", async () => {
    show();

    await screen.findByText("Séances sur le dernier créneau");
    const cells = Array.from(document.querySelectorAll<HTMLElement>("[data-closed]"));
    expect(cells.map((c) => c.dataset.slotCell)).toEqual(["FRI-2", "FRI-3"]);
    expect(cells.every((c) => c.textContent === "Fermé")).toBe(true);
  });

  it("explains a late-slot penalty", async () => {
    show();

    expect(await screen.findByText(/: dernier créneau, Lundi 14:45/)).toBeInTheDocument();
  });
});
