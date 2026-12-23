import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";
import { E, LIST, run, storedRunRoutes } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

const highlighted = () =>
  [...document.querySelectorAll<HTMLElement>("[data-highlighted]")].map((el) => el.dataset.tile);

async function showRun(detail = run()) {
  mockApi([{ path: LIST, body: [detail] }, ...storedRunRoutes(detail)]);
  renderWithProviders(<TimetableScreen establishmentId={E} />);
  return screen.findByRole("region", { name: "Rapport de score" });
}

describe("score report", () => {
  it("details each criterion and translates its penalties", async () => {
    const report = await showRun();

    expect(within(report).getByText("Total : 76")).toBeInTheDocument();
    expect(within(report).getByText("Trous des enseignants")).toBeInTheDocument();
    expect(within(report).getByText("6 × 4 = 24")).toBeInTheDocument();
    expect(
      within(report).getByRole("button", {
        name: "Enseignant Français : créneau à éviter, Lundi 14:45",
      }),
    ).toBeInTheDocument();
  });

  it("a penalty shows its teacher's view and points out its sessions and gap", async () => {
    const user = userEvent.setup();
    const report = await showRun();
    expect(highlighted()).toEqual([]);

    const gap = within(report).getByRole("button", {
      name: "Enseignant Maths : trou, Lundi 10:15",
    });
    await user.click(gap);

    expect(gap).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("group", { name: "Emploi du temps : Enseignant Maths" })).toBeVisible();
    expect(highlighted()).toEqual(["L1#0", "L4#0"]); // before and after the gap
    expect(document.querySelector('[data-slot-cell="MON-1"]')).toHaveTextContent("Trou");
    expect(document.querySelector('[data-tile="L1#1"]')).toHaveClass("opacity-35");

    await user.click(screen.getByRole("button", { name: "Effacer la mise en évidence" }));
    expect(highlighted()).toEqual([]);
    expect(gap).toHaveAttribute("aria-pressed", "false");
  });

  it("says when there is nothing to improve", async () => {
    const report = await showRun(
      run({ score: { total: 0, weeks: 1, criteria: [], penalties: [] }, objective_value: 0 }),
    );

    expect(within(report).getByText("Aucune pénalité.")).toBeInTheDocument();
  });
});
