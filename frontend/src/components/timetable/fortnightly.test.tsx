import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Assignment, Instance } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, LIST, MINI, VALID, run } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

// L3 (G1, INFO, double session) held every other week: week A on Wednesday morning.
const INSTANCE: Instance = {
  ...MINI,
  lessons: MINI.lessons.map((l) =>
    l.id === "L3" ? { ...l, sessions_per_week: 0, fortnightly_sessions: 1 } : l,
  ),
};
const ASSIGNMENTS: Assignment[] = VALID.map((a) =>
  a.lesson_id === "L3" ? { ...a, week: "A" } : a,
);
const DETAIL = run({
  objective_value: 152,
  best_bound: 152,
  weeks: 2,
  score: {
    total: 152,
    weeks: 2,
    criteria: [
      { criterion: "TEACHER_DAY", weight: 8, count: 10, penalty: 80, count_a: 5, count_b: 5 },
      { criterion: "TEACHER_GAP", weight: 6, count: 12, penalty: 72, count_a: 4, count_b: 8 },
    ],
    penalties: [
      {
        criterion: "TEACHER_GAP",
        message: "teacher 'T1' has a gap on MON period 1 in week B",
        teacher_id: "T1",
        day: "MON",
        period: 1,
        sessions: [],
        week: "B",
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
    { path: `${base}/assignments`, body: ASSIGNMENTS },
  ]);
  renderWithProviders(<TimetableScreen establishmentId={E} />);
}

describe("sessions every other week", () => {
  it("puts a week-A session on the top half of its cell, labelled Q · sem. A", async () => {
    show();

    const tile = await screen.findByRole("article", { name: /Mercredi, 08:30.*Q · sem\. A/ });
    expect(within(tile).getByText("Q · sem. A")).toHaveAttribute("data-week", "A");
    const cell = tile.closest("li")!;
    expect(cell.style.alignSelf).toBe("start");
    expect(cell.style.height).toBe("calc(50% - 0.125rem)");
    // A weekly session keeps the whole cell.
    const weekly = document.querySelector<HTMLElement>('[data-tile="L1#0"]')!.closest("li")!;
    expect(weekly.style.height).toBe("");
  });

  it("shows the score per week, with weeks A and B in the report", async () => {
    show();

    expect(await screen.findByRole("status", { name: "Score" })).toHaveTextContent("76");
    const report = await screen.findByRole("region", { name: "Rapport de score" });
    expect(within(report).getByText("Par semaine : 76")).toBeInTheDocument();
    expect(within(report).getByText("Semaine A : 64 · semaine B : 88")).toBeInTheDocument();
    expect(within(report).getByText("(A 4 · B 8)")).toBeInTheDocument();
    expect(
      within(report).getByRole("button", {
        name: "Enseignant Maths : trou, Lundi 10:15 (semaine B)",
      }),
    ).toBeInTheDocument();
    const history = screen.getByRole("table", { name: "Historique" });
    expect(within(history).getAllByRole("row")[1]).toHaveTextContent("76");
  });
});
