import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { navigation } from "@/test/navigation";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, LIST, run, storedRunRoutes } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

describe("run history", () => {
  const latest = run({ id: "latest", started_by: "Amel" });
  const older = run({
    id: "older",
    status: "FEASIBLE",
    objective_value: 120,
    created_at: "2026-12-11T15:30:00Z",
    started_at: "2026-12-11T15:30:01Z",
    finished_at: "2026-12-11T15:31:01Z",
  });
  // Failed before starting (queue unreachable): no duration.
  const failed = run({
    id: "failed",
    job_status: "failed",
    status: null,
    objective_value: null,
    started_at: null,
  });

  it("lists every run with status, score and duration", async () => {
    mockApi([{ path: LIST, body: [latest, failed, older] }, ...storedRunRoutes(latest)]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    const table = await screen.findByRole("table", { name: "Historique" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent)).toEqual([
      expect.stringMatching(/OptimalAmel763,5 sAffiché$/),
      // Who started it: unknown for the runs made before accounts existed.
      expect.stringMatching(/Échec———Afficher$/),
      expect.stringMatching(/Terminé—12060 sAfficher$/),
    ]);
    expect(rows[0]).toHaveAttribute("aria-current", "true");
  });

  it("shows a run when clicked", async () => {
    const user = userEvent.setup();
    mockApi([
      { path: LIST, body: [latest, older] },
      ...storedRunRoutes(latest),
      ...storedRunRoutes(older),
    ]);
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    const table = await screen.findByRole("table", { name: "Historique" });

    await user.click(within(table).getByRole("button", { name: "Afficher" }));

    expect(navigation.replace).toHaveBeenCalledWith("/?run=older", { scroll: false });
  });
});
