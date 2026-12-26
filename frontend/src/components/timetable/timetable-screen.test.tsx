import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { outsideHistory } from "@/test/event-source";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, run, storedRunRoutes } from "@/test/timetable-fixtures";

import { TimetableScreen } from "./timetable-screen";

const LIST = `/establishments/${E}/solves`;

describe("TimetableScreen", () => {
  it("lets a reader view and export a run, never start one", async () => {
    const ok = run();
    mockApi([
      { path: LIST, body: [ok] },
      ...storedRunRoutes(ok),
      { path: `/establishments/${E}`, body: { id: E, name: "C", role: "reader" } },
    ]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    expect(await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" })).toBeVisible();
    expect(screen.getAllByRole("button", { name: /Exporter/ }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Générer" })).not.toBeInTheDocument();
  });

  it("offers Générer again when the run ended before its panel opened", async () => {
    // A run solved in under a second: the list read at the start still says queued, the
    // run itself says succeeded, so no live stream opens to refresh the list at its end.
    const ok = run();
    let reads = 0;
    mockApi([
      {
        path: LIST,
        get body() {
          reads += 1;
          return reads === 1 ? [{ ...ok, job_status: "queued", status: null }] : [ok];
        },
      },
      ...storedRunRoutes(ok),
    ]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    expect(await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" })).toBeVisible();
    expect(await screen.findByRole("button", { name: "Générer" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Annuler" })).not.toBeInTheDocument();
  });

  it("shows a Zellige empty state when nothing was generated", async () => {
    mockApi([{ path: LIST, body: [] }]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    expect(await screen.findByText(/Aucun emploi du temps pour l'instant/)).toBeInTheDocument();
  });

  it("shows the latest succeeded run by group, with its badges", async () => {
    const failed = run({ id: "failed", job_status: "failed", status: null });
    const ok = run();
    mockApi([{ path: LIST, body: [failed, ok] }, ...storedRunRoutes(ok)]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    const grid = await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" });
    const tiles = within(grid).getAllByRole("article");
    expect(tiles).toHaveLength(5); // L1 ×2, L2 ×2, L3 (double)
    expect(
      within(grid).getByRole("article", {
        name: "Mercredi, 08:30–11:45 : Informatique, TD, Enseignant Informatique, Labo info",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("0 conflit, vérifié")).toBeInTheDocument();
    expect(outsideHistory("Optimal")).toHaveLength(1);
    expect(screen.getByRole("status", { name: "Score" })).toHaveTextContent("76");
  });

  it("paints each subject with its stored colour, the one of the PDF", async () => {
    const ok = run();
    mockApi([
      { path: LIST, body: [ok] },
      { path: `/establishments/${E}/subject-colours`, body: { INFO: "rose" } },
      ...storedRunRoutes(ok),
    ]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    const info = await screen.findByRole("article", { name: /^Mercredi, 08:30–11:45/ });
    await waitFor(() => expect(info.style.background).toBe("var(--color-tile-rose)"));
    // MATH and FR have none stored (not possible through the API): the first free colours.
    const backgrounds = new Set(
      screen.getAllByRole("article").map((tile) => tile.style.background),
    );
    expect(backgrounds).toEqual(
      new Set([
        "var(--color-tile-rose)",
        "var(--color-tile-cobalt)",
        "var(--color-tile-terracotta)",
      ]),
    );
  });

  it("places a double session over two rows, under its day, with a break band", async () => {
    const ok = run();
    mockApi([{ path: LIST, body: [ok] }, ...storedRunRoutes(ok)]);

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    const tile = await screen.findByRole("article", { name: /^Mercredi, 08:30–11:45/ });
    const cell = tile.parentElement as HTMLElement;
    expect(cell.style.gridColumn).toBe("4"); // time column, MON, TUE, WED
    expect(cell.style.gridRow).toBe("2 / span 2");
    expect(screen.getByText("Pause")).toBeInTheDocument();
  });

  it("switches to the teacher and room views", async () => {
    const user = userEvent.setup();
    const ok = run();
    mockApi([{ path: LIST, body: [ok] }, ...storedRunRoutes(ok)]);
    renderWithProviders(<TimetableScreen establishmentId={E} />);
    await screen.findByRole("group", { name: "Emploi du temps : Groupe 1" });

    await user.click(screen.getByRole("radio", { name: "Enseignant" }));
    const teacher = screen.getByRole("group", { name: "Emploi du temps : Enseignant Maths" });
    expect(within(teacher).getAllByRole("article")).toHaveLength(4);

    await user.click(screen.getByRole("radio", { name: "Salle" }));
    const room = screen.getByRole("group", { name: "Emploi du temps : Salle 1" });
    expect(within(room).getAllByRole("article")).toHaveLength(8);
  });

  it("explains a run without a timetable", async () => {
    const infeasible = run({ status: "INFEASIBLE", objective_value: null, score: null });
    mockApi([{ path: LIST, body: [infeasible] }, ...storedRunRoutes(infeasible)]);
    const { navigation } = await import("@/test/navigation");
    navigation.search = new URLSearchParams({ run: infeasible.id });

    renderWithProviders(<TimetableScreen establishmentId={E} />);

    expect(await screen.findByText(/Aucun emploi du temps ne respecte/)).toBeInTheDocument();
    expect(screen.queryByText("0 conflit, vérifié")).not.toBeInTheDocument();
  });
});
