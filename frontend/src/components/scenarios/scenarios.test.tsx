import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ScenarioComparison, ScenarioDetail } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";
import { E, MINI, run } from "@/test/timetable-fixtures";
import { PUBLISHED, TERM } from "@/test/version-fixtures";

import { EMPTY, toChange } from "./change-form";
import { ScenariosScreen, solving } from "./scenarios-screen";

const S = `/establishments/${E}/terms/${TERM.id}/scenarios`;
const ADD_ROOM = {
  type: "add_room" as const,
  label: "Salle de la mairie",
  room: { id: "R9", name: "Salle 9", capacity: 40, kind: "standard" as const, unavailable: [] },
};
const CLOSE_FRIDAY = { type: "close_slot" as const, label: null, slot: { day: "FRI" as const } };

function scenario(overrides: Partial<ScenarioDetail> = {}): ScenarioDetail {
  return {
    id: "s1",
    term_id: TERM.id,
    name: "Avec la mairie",
    base_version_id: PUBLISHED.id,
    base_version_number: 1,
    change_count: 2,
    created_by: "Admin",
    created_at: "2026-12-26T10:00:00Z",
    updated_at: "2026-12-26T10:00:00Z",
    latest_run: {
      ...run({ id: "run-s" }),
      kind: "scenario",
      scenario_id: "s1",
    },
    stale: false,
    changes: [ADD_ROOM, CLOSE_FRIDAY],
    issues: [],
    errors: [],
    ...overrides,
  };
}

function comparison(overrides: Partial<ScenarioComparison> = {}): ScenarioComparison {
  return {
    scenario_run_id: "run-s",
    control_run_id: "run-c",
    ready: true,
    feasible: true,
    stale: false,
    threshold: 0.03,
    published_version_id: PUBLISHED.id,
    published_version_number: 1,
    diagnosis: null,
    deltas: [
      {
        indicator: "teacher_days",
        control: 3.3,
        scenario: 3,
        relative: -0.1,
        verdict: "better",
        published: 3.3,
      },
      {
        indicator: "score",
        control: 76,
        scenario: 77,
        relative: 0.013,
        verdict: "not_significant",
        published: 80,
      },
      {
        indicator: "room_occupancy",
        control: 0.4,
        scenario: 0.35,
        relative: -0.05,
        verdict: "neutral",
        published: 0.4,
      },
    ],
    ...overrides,
  };
}

function routes(detail = scenario(), result = comparison(), role: "admin" | "reader" = "admin") {
  return [
    { path: `/establishments/${E}`, body: { id: E, name: "Centre", role } },
    { path: `/establishments/${E}/terms`, body: [TERM] },
    { path: S, body: [detail] },
    { path: `${S}/s1`, body: detail },
    { path: `${S}/s1/comparison`, body: result },
    { path: `/establishments/${E}/versions/${PUBLISHED.id}/instance`, body: MINI },
    { path: `/establishments/${E}/versions`, body: [PUBLISHED] },
    {
      path: `/establishments/${E}/solves/durations`,
      body: { sessions: 10, large: false, durations: [30, 60, 120], default: 60 },
    },
  ];
}

describe("ScenariosScreen", () => {
  it("compares the scenario with its control, the published version aside", async () => {
    mockApi(routes());
    renderWithProviders(<ScenariosScreen establishmentId={E} />);

    // Waiting by text: a role query on every DOM change of the loading would cost more than
    // the screen itself; the roles are checked once it is there.
    await screen.findByText("Fermer Vendredi (toute la journée)");
    const changes = screen.getByRole("list", { name: "Changements" });
    expect(
      within(changes)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Salle de la mairie", "Fermer Vendredi (toute la journée)"]);

    const table = await screen.findByRole("table", { name: "Comparaison avec le témoin" });
    const row = (key: string) => table.querySelector(`[data-indicator="${key}"]`)!;
    expect(row("teacher_days")).toHaveTextContent("Mieux");
    expect(row("score")).toHaveTextContent("Écart non significatif");
    expect(row("room_occupancy")).toHaveTextContent("Sans verdict");
    expect(
      within(table).getByRole("columnheader", { name: "Version publiée v1 (info)" }),
    ).toBeTruthy();
    expect(screen.getByText(/Sous 3\s% d'écart/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer un brouillon" })).toBeEnabled();
  });

  it("explains a scenario without timetable by its changes", async () => {
    mockApi(
      routes(
        scenario({
          latest_run: {
            ...run({ id: "run-s", status: "INFEASIBLE" }),
            kind: "scenario",
            scenario_id: "s1",
          },
        }),
        comparison({
          ready: false,
          feasible: false,
          deltas: [],
          diagnosis: {
            proved: true,
            causes: [
              {
                code: "changes",
                entity: "scenario",
                id: "",
                needed: 0,
                available: 0,
                changes: [1],
                together: false,
              },
              {
                code: "too_few_slots",
                entity: "lesson",
                id: "L1",
                needed: 2,
                available: 1,
                changes: [],
                together: false,
              },
            ],
          },
        }),
      ),
    );
    renderWithProviders(<ScenariosScreen establishmentId={E} />);

    const box = await screen.findByRole("region", {
      name: "Aucun emploi du temps n'existe avec ces données",
    });
    expect(box).toHaveTextContent("Retirer un seul de ces changements suffit :");
    expect(box).toHaveTextContent("Fermer Vendredi (toute la journée)");
    // By name, with the singular: "un jour", not "1 jours".
    expect(box).toHaveTextContent(
      "Le cours Mathématiques · Groupe 1 demande 2 séances par semaine mais n'a qu'un jour possible",
    );
    expect(screen.queryByRole("button", { name: "Créer un brouillon" })).not.toBeInTheDocument();
  });

  it("adds a named change and marks an edited scenario's result obsolete", async () => {
    const { calls } = mockApi([
      { method: "PATCH", path: `${S}/s1`, body: scenario({ stale: true }) },
      ...routes(scenario(), comparison({ stale: true })),
    ]);
    renderWithProviders(<ScenariosScreen establishmentId={E} />);

    expect(await screen.findByText(/Résultat obsolète/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Créer un brouillon" })).not.toBeInTheDocument();

    const form = await screen.findByRole("form", { name: "Ajouter un changement" });
    await userEvent.click(within(form).getByRole("combobox", { name: "Salle" }));
    await userEvent.click(await screen.findByRole("option", { name: "Labo info" }));
    await userEvent.type(
      within(form).getByLabelText("Nom du changement (facultatif)"),
      "Sans le labo",
    );
    await userEvent.click(within(form).getByRole("button", { name: "Ajouter" }));

    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
      changes: [
        ADD_ROOM,
        CLOSE_FRIDAY,
        { type: "remove_room", label: "Sans le labo", room_id: "LAB" },
      ],
    });
  });

  it("lets a reader read, not change", async () => {
    mockApi(routes(scenario(), comparison(), "reader"));
    renderWithProviders(<ScenariosScreen establishmentId={E} />);
    expect(await screen.findByRole("table", { name: "Comparaison avec le témoin" })).toBeTruthy();
    expect(screen.queryByRole("form", { name: "Ajouter un changement" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Calculer" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau scénario" })).not.toBeInTheDocument();
  });
});

describe("scenario helpers", () => {
  it("builds a change only once every field is there", () => {
    expect(toChange({ ...EMPTY, type: "add_room", id: "R9", name: "Salle 9" })).toBeNull();
    expect(
      toChange({ ...EMPTY, type: "add_room", id: "R9", name: "Salle 9", capacity: "40" }),
    ).toEqual({
      ...ADD_ROOM,
      label: null,
    });
    expect(toChange({ ...EMPTY, type: "set_weight", value: "1001" })).toBeNull();
    expect(toChange({ ...EMPTY, type: "close_slot", day: "SAT" })).toEqual({
      type: "close_slot",
      label: null,
      slot: { day: "SAT", period: null },
    });
    expect(toChange({ ...EMPTY, type: "open_slot", day: "SAT", period: "1" })).toMatchObject({
      slot: { day: "SAT", period: 1 },
    });
    expect(toChange({ ...EMPTY, type: "teacher_avoid", day: "TUE" })).toBeNull(); // no teacher
    expect(
      toChange({ ...EMPTY, type: "teacher_avoid", target: "T1", day: "TUE", period: "0" }),
    ).toEqual({
      type: "teacher_avoid",
      label: null,
      teacher_id: "T1",
      slots: [{ day: "TUE", period: 0 }],
    });
  });

  it("polls while a solve is queued or running", () => {
    expect(solving(scenario())).toBe(false);
    expect(
      solving(scenario({ latest_run: { ...scenario().latest_run!, job_status: "running" } })),
    ).toBe(true);
    expect(solving(scenario({ latest_run: null }))).toBe(false);
  });
});
