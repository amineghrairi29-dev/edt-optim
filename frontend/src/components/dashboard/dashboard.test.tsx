import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Dashboard, TeacherLoad } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, MINI } from "@/test/timetable-fixtures";
import { PUBLISHED, TERM } from "@/test/version-fixtures";

import { DashboardScreen, scenarioState } from "./dashboard-screen";
import { share } from "./room-heatmap";
import { FIRST, ranked } from "./teacher-loads";

const URL = `/establishments/${E}/terms/${TERM.id}/dashboard`;

const load = (teacher_id: string, name: string, periods: number): TeacherLoad => ({
  teacher_id,
  name,
  periods,
  days: 3,
  gaps: 1,
});

function dashboard(overrides: Partial<Dashboard> = {}): Dashboard {
  return {
    term_id: TERM.id,
    version: PUBLISHED,
    indicators: [
      { indicator: "score", value: 76 },
      { indicator: "teacher_days", value: 3.25 },
      { indicator: "room_occupancy", value: 0.4 },
    ],
    room_use: [
      { day: "MON", period: 0, used: 2, open: 2 },
      { day: "MON", period: 1, used: 1, open: 2 },
      { day: "TUE", period: 0, used: 0, open: 0 },
      { day: "TUE", period: 1, used: 0, open: 2 },
    ],
    teacher_loads: [load("T1", "Enseignant Un", 4), load("T2", "Enseignant Deux", 6)],
    scenarios: [
      {
        id: "s1",
        name: "Sans la salle 2",
        change_count: 1,
        stale: false,
        feasible: true,
        ready: true,
        better: 2,
        worse: 1,
      },
      {
        id: "s2",
        name: "Samedi ouvert",
        change_count: 2,
        stale: false,
        feasible: null,
        ready: false,
        better: 0,
        worse: 0,
      },
    ],
    ...overrides,
  };
}

function routes(body: Dashboard) {
  return [
    { path: `/establishments/${E}/terms`, body: [TERM] },
    { path: URL, body },
    { path: `/establishments/${E}/versions/${PUBLISHED.id}/instance`, body: MINI },
  ];
}

describe("DashboardScreen", () => {
  it("shows the published version's indicators, rooms, teachers and scenarios", async () => {
    mockApi(routes(dashboard()));

    renderWithProviders(<DashboardScreen establishmentId={E} />);

    const tiles = await screen.findByRole("list", { name: "Indicateurs de la version publiée" });
    const tile = (key: string) => tiles.querySelector(`[data-indicator="${key}"]`)!;
    expect(tile("score")).toHaveTextContent("76");
    expect(tile("teacher_days")).toHaveTextContent("3,3"); // one decimal
    expect(tile("room_occupancy")).toHaveTextContent("40 %");
    expect(screen.getByRole("link", { name: "Version publiée : v1" })).toBeInTheDocument();

    // Rooms: a full slot, a closed one; the numbers on hover and focus.
    const grid = screen.getByRole("grid", { name: "Occupation des salles" });
    const full = await within(grid).findByRole("gridcell", { name: /^Lundi 08:30–10:00/ });
    expect(full).toHaveAttribute("data-share", "1");
    expect(full).toHaveAccessibleName(/^Lundi 08:30–10:00 : salles occupées : 2 sur 2 \(100\s%\)$/);
    expect(within(grid).getByRole("gridcell", { name: /^Mardi 08:30–10:00 : Fermé/ })).toBeTruthy();

    // Teachers: heaviest first.
    const bars = screen.getByRole("list", { name: "Charge des enseignants" });
    expect(
      within(bars)
        .getAllByRole("listitem")
        .map((li) => li.getAttribute("data-teacher")),
    ).toEqual(["T2", "T1"]);
    expect(within(bars).getAllByRole("listitem")[0]).toHaveAccessibleName(
      "Enseignant Deux — créneaux : 6 · jours : 3 · trous : 1",
    );

    const scenarios = screen.getByRole("region", { name: "Scénarios" });
    expect(within(scenarios).getByText(/2 indicateurs meilleurs, 1 moins bon/)).toBeTruthy();
    expect(within(scenarios).getByText("Pas encore calculé")).toBeTruthy();
  });

  it("gives every value in a table too", async () => {
    mockApi(routes(dashboard()));
    renderWithProviders(<DashboardScreen establishmentId={E} />);
    await screen.findByRole("grid", { name: "Occupation des salles" });

    const [rooms] = screen.getAllByRole("button", { name: "Voir le tableau" });
    await userEvent.click(rooms!);
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(5); // header + 4 slots
    expect(within(table).getByText("50 %")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Voir le graphique" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("without a published version, shows the scenarios only", async () => {
    mockApi(
      routes(
        dashboard({
          version: null,
          indicators: [],
          room_use: [],
          teacher_loads: [],
          scenarios: [],
        }),
      ),
    );
    renderWithProviders(<DashboardScreen establishmentId={E} />);
    expect(await screen.findByText(/Aucune version publiée pour ce semestre/)).toBeInTheDocument();
    expect(screen.queryByRole("grid")).not.toBeInTheDocument();
    expect(screen.getByText("Aucun scénario pour ce semestre.")).toBeInTheDocument();
  });

  it("isolates names in Arabic", async () => {
    mockApi(routes(dashboard()));
    renderWithProviders(<DashboardScreen establishmentId={E} />, { dir: "rtl" });
    const bars = await screen.findByRole("list", { name: "Charge des enseignants" });
    expect(bars.querySelector("bdi")).toHaveTextContent("Enseignant Deux");
  });
});

describe("dashboard helpers", () => {
  it("ranks teachers, heaviest first then by name", () => {
    const rows = ranked([load("a", "B", 2), load("b", "A", 2), load("c", "C", 5)]);
    expect(rows.map((r) => r.teacher_id)).toEqual(["c", "b", "a"]);
    expect(FIRST).toBe(12);
  });

  it("reads a closed slot as no share", () => {
    expect(share({ day: "MON", period: 0, used: 0, open: 0 })).toBeNull();
    expect(share({ day: "MON", period: 0, used: 1, open: 4 })).toBe(0.25);
  });

  it("names a scenario's state, obsolete first", () => {
    const base = dashboard().scenarios[0]!;
    expect(scenarioState(base)).toBe("ready");
    expect(scenarioState({ ...base, stale: true })).toBe("stale");
    expect(scenarioState({ ...base, feasible: false, ready: false })).toBe("infeasible");
    expect(scenarioState({ ...base, feasible: null, ready: false })).toBe("waiting");
  });
});
