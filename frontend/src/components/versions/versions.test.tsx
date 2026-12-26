import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { navigation } from "@/test/navigation";
import { mockApi, renderWithProviders } from "@/test/render";
import { E } from "@/test/timetable-fixtures";
import { PUBLISHED, TERM, version, versionRoutes } from "@/test/version-fixtures";

import { ChangesScreen } from "./changes-screen";
import { VersionScreen } from "./version-screen";
import { VersionsScreen } from "./versions-screen";

const V = `/establishments/${E}/versions`;

describe("VersionsScreen", () => {
  it("lists the versions of the latest term with their status", async () => {
    mockApi(versionRoutes());

    renderWithProviders(<VersionsScreen establishmentId={E} />);

    const list = await screen.findByRole("list", { name: "Versions" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((r) => r.getAttribute("data-version"))).toEqual(["2", "1"]);
    expect(within(rows[0]!).getByText("Brouillon")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Publiée")).toBeInTheDocument();
    expect(within(rows[1]!).getByText(/Publiée par Admin/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouveau brouillon" })).toBeEnabled();
  });

  it("gives readers no action", async () => {
    mockApi([
      { path: V, body: [PUBLISHED] },
      { path: `/establishments/${E}`, body: { id: E, name: "C", role: "reader" } },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionsScreen establishmentId={E} />);

    expect(await screen.findByRole("list", { name: "Versions" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau brouillon" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nouveau semestre" })).not.toBeInTheDocument();
  });

  it("asks for a term first", async () => {
    mockApi([
      { path: `/establishments/${E}/terms`, body: [] },
      { path: V, body: [] },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionsScreen establishmentId={E} />);

    expect(await screen.findByText("Aucun semestre pour l'instant.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nouveau brouillon" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Nouveau semestre" }));
    expect(await screen.findByRole("dialog", { name: "Nouveau semestre" })).toBeInTheDocument();
  });

  it("keeps the solve it was opened from after a first term is created", async () => {
    // From « Créer une version » on a solve, with no term yet: creating the term rewrites
    // the URL. The list of solves may still be stale (a solve ended in under a second): the
    // draft is made from the solve chosen, never from « the latest » of that list.
    navigation.search = new URLSearchParams("fromRun=run-1");
    navigation.replace.mockImplementation((url: string) => {
      navigation.search = new URLSearchParams(url.split("?")[1] ?? "");
    });
    let created = false;
    const draft = version();
    const { calls } = mockApi([
      {
        path: `/establishments/${E}/terms`,
        get body() {
          return created ? [TERM] : [];
        },
      },
      {
        method: "POST",
        path: `/establishments/${E}/terms`,
        status: 201,
        get body() {
          created = true;
          return TERM;
        },
      },
      { path: `/establishments/${E}/solves`, body: [] },
      { method: "POST", path: V, status: 201, body: draft },
      { path: V, body: [] },
    ]);

    renderWithProviders(<VersionsScreen establishmentId={E} />);

    await userEvent.click(await screen.findByRole("button", { name: "Nouveau semestre" }));
    const term = await screen.findByRole("dialog", { name: "Nouveau semestre" });
    await userEvent.type(within(term).getByLabelText("Libellé"), TERM.label);
    await userEvent.click(within(term).getByRole("button", { name: "Créer le semestre" }));

    const dialog = await screen.findByRole("dialog", { name: "Nouveau brouillon" });
    const submit = within(dialog).getByRole("button", { name: "Créer le brouillon" });
    expect(submit).toBeEnabled();
    await userEvent.click(submit);
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST" && c.url === V)?.body).toMatchObject({
        run_id: "run-1",
        term_id: TERM.id,
      }),
    );
  });
});

describe("PublishDialog", () => {
  it("shows the changes by group and by teacher before publishing", async () => {
    const { calls } = mockApi([
      { method: "POST", path: `${V}/v2/publish`, body: version({ status: "published" }) },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v2" />);
    await userEvent.click(await screen.findByRole("button", { name: "Publier" }));

    const dialog = await screen.findByRole("dialog", { name: "Publier la v2" });
    expect(await within(dialog).findByText(/par rapport à la v1/)).toBeInTheDocument();
    expect(dialog.querySelector('[data-count="moved"]')).toHaveTextContent("1Déplacée");
    expect(dialog.querySelector('[data-count="teacher"]')).toHaveTextContent("2Enseignant");
    // By group: G1 (L2 moved) and G2 (L4's teacher).
    expect(within(dialog).getByRole("heading", { name: /Groupe 1/ })).toBeInTheDocument();
    expect(within(dialog).getByRole("heading", { name: /Groupe 2/ })).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("radio", { name: "Par enseignant" }));
    // Both teachers of L4 see the change; T2 sees the move.
    for (const name of ["Enseignant Maths", "Enseignant Informatique", "Enseignant Français"]) {
      expect(within(dialog).getByRole("heading", { name: new RegExp(name) })).toBeInTheDocument();
    }
    expect(within(dialog).getByText("La v1 sera archivée.")).toBeInTheDocument();

    await userEvent.click(within(dialog).getByRole("button", { name: "Publier la v2" }));
    await waitFor(() => expect(calls.some((c) => c.url === `${V}/v2/publish`)).toBe(true));
    expect(calls.find((c) => c.url === `${V}/v2/publish`)?.body).toEqual({
      expected_published_id: "v1",
      confirm_scenario_changes: false,
    });
  });

  it("asks again when another version was published meanwhile", async () => {
    mockApi([
      {
        method: "POST",
        path: `${V}/v2/publish`,
        status: 409,
        body: {
          type: "/problems/conflict",
          title: "Conflict",
          status: 409,
          detail: "another version was published in this term meanwhile",
          errors: [{ code: "published_changed", message: "another version was published" }],
        },
      },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v2" />);
    await userEvent.click(await screen.findByRole("button", { name: "Publier" }));
    const dialog = await screen.findByRole("dialog", { name: "Publier la v2" });
    await userEvent.click(await within(dialog).findByRole("button", { name: "Publier la v2" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Une autre version a été publiée entre-temps",
    );
  });
});

describe("PublishDialog of a scenario's draft", () => {
  it("lists the changes absent from the data and needs an explicit confirmation", async () => {
    const draft = version({
      from_scenario: true,
      scenario_changes: [
        {
          type: "add_room",
          label: null,
          room: { id: "R9", name: "Salle 9", capacity: 40, kind: "standard", unavailable: [] },
        },
        { type: "close_slot", label: null, slot: { day: "SAT", period: null } },
        {
          type: "teacher_unavailable",
          label: null,
          teacher_id: "T2",
          slots: [{ day: "MON", period: null }],
        },
      ],
    });
    const { calls } = mockApi([
      {
        method: "POST",
        path: `${V}/v2/publish`,
        status: 409,
        body: {
          type: "/problems/conflict",
          title: "Conflict",
          status: 409,
          detail: "this version depends on scenario changes that are not in the data",
          errors: [
            // By index into the version's changes (the 2nd is already in the data).
            { code: "scenario_changes_pending", message: "add room R9", entity: "change", id: "0" },
            {
              code: "scenario_changes_pending",
              message: "teacher T2 unavailable: MON",
              entity: "change",
              id: "2",
            },
          ],
        },
      },
      ...versionRoutes(draft),
    ]);

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v2" />);
    await userEvent.click(await screen.findByRole("button", { name: "Publier" }));
    const dialog = await screen.findByRole("dialog", { name: "Publier la v2" });
    expect(within(dialog).getByText(/Cette version vient d'un scénario/)).toBeInTheDocument();
    await userEvent.click(await within(dialog).findByRole("button", { name: "Publier la v2" }));

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent("Cette version dépend de changements absents des données");
    // Worded in the interface language with names, not the API's English with codes.
    expect(
      within(alert)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      "Ajouter la salle Salle 9 (40 places)",
      "Enseignant Français indisponible : Lundi (toute la journée)",
    ]);
    const again = within(dialog).getByRole("button", { name: "Publier quand même la v2" });
    expect(again).toBeDisabled(); // blocked until confirmed

    await userEvent.click(within(dialog).getByRole("checkbox", { name: /Je confirme publier/ }));
    expect(again).toBeEnabled();
    await userEvent.click(again);
    await waitFor(() =>
      expect(calls.filter((c) => c.url === `${V}/v2/publish`).map((c) => c.body)).toEqual([
        { expected_published_id: "v1", confirm_scenario_changes: false },
        { expected_published_id: "v1", confirm_scenario_changes: true },
      ]),
    );
  });
});

describe("VersionScreen", () => {
  it("lets an admin edit a draft, with the effect on the score first", async () => {
    const effect = {
      allowed: true,
      violations: [],
      effect: {
        weeks: 1,
        total_before: 76,
        total_after: 68,
        criteria: [
          {
            criterion: "TEACHER_DAY",
            weight: 8,
            count_before: 5,
            count_after: 4,
            penalty_before: 40,
            penalty_after: 32,
          },
        ],
        audiences: [
          {
            kind: "teacher",
            id: "T2",
            name: "Enseignant Français",
            penalty_before: 16,
            penalty_after: 8,
            edited: true,
          },
          {
            kind: "group",
            id: "G1",
            name: "Groupe 1",
            penalty_before: 0,
            penalty_after: 0,
            edited: true,
          },
        ],
      },
    };
    const { calls } = mockApi([
      { method: "POST", path: `${V}/v2/edits/preview`, body: effect },
      {
        method: "POST",
        path: `${V}/v2/edits`,
        status: 201,
        body: { version: version({ revision: 1 }), edit: {} },
      },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v2" />);
    const tile = await screen.findByRole("button", { name: /Lundi, 10:15–11:45 : Français/ });
    await userEvent.click(tile);
    const dialog = await screen.findByRole("dialog", { name: "Modifier la séance" });
    expect(within(dialog).getByRole("button", { name: "Valider" })).toBeDisabled();

    await userEvent.click(within(dialog).getByRole("combobox", { name: "Jour" }));
    await userEvent.click(await screen.findByRole("option", { name: "Mercredi" }));

    const shown = await within(dialog).findByText("76 → 68");
    expect(shown).toBeInTheDocument();
    expect(within(dialog).getByText("Jours de présence des enseignants")).toBeInTheDocument();
    expect(dialog.querySelector('[data-audience="teacher:T2"]')).toHaveTextContent("16 → 8");
    await userEvent.click(within(dialog).getByRole("button", { name: "Valider" }));

    await waitFor(() =>
      expect(calls.some((c) => c.method === "POST" && c.url === `${V}/v2/edits`)).toBe(true),
    );
    expect(calls.find((c) => c.method === "POST" && c.url === `${V}/v2/edits`)?.body).toEqual({
      kind: "move",
      lesson_id: "L2",
      session_index: 0,
      day: "WED",
      start_period: 1,
      week: null,
      room_id: null,
      revision: 0,
      reason: null,
    });
  });

  it("shows why an edit is refused", async () => {
    mockApi([
      {
        method: "POST",
        path: `${V}/v2/edits/preview`,
        body: {
          allowed: false,
          violations: [{ code: "teacher_conflict", message: "T2 teaches twice" }],
          effect: null,
        },
      },
      ...versionRoutes(),
    ]);

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v2" />);
    await userEvent.click(
      await screen.findByRole("button", { name: /Lundi, 10:15–11:45 : Français/ }),
    );
    const dialog = await screen.findByRole("dialog", { name: "Modifier la séance" });
    await userEvent.click(within(dialog).getByRole("radio", { name: "Enseignant" }));
    await userEvent.click(within(dialog).getByRole("combobox", { name: "Nouvel enseignant" }));
    await userEvent.click(await screen.findByRole("option", { name: "Enseignant Maths" }));

    expect(
      await within(dialog).findByText("L'enseignant a déjà cours à ce moment."),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Valider" })).toBeDisabled();
  });

  it("keeps a published version read-only", async () => {
    mockApi(versionRoutes(PUBLISHED));

    renderWithProviders(<VersionScreen establishmentId={E} versionId="v1" />);

    expect(await screen.findByRole("button", { name: "Réviser" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publier" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Lundi, 10:15/ })).not.toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Version publiée : elle ne change plus.");
  });
});

describe("ChangesScreen", () => {
  it("lists the changes by group, then by teacher, one or all", async () => {
    mockApi(versionRoutes());

    renderWithProviders(<ChangesScreen establishmentId={E} versionId="v2" />);

    expect(
      await screen.findByRole("heading", { name: "Changements de la v2" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Par rapport à la v1")).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector('[data-change="moved"]')).not.toBeNull());
    const moved = document.querySelector('[data-change="moved"]');
    expect(moved).toHaveTextContent("Lundi 10:15");
    expect(moved).toHaveTextContent("Mercredi 10:15");

    await userEvent.click(screen.getByRole("radio", { name: "Par enseignant" }));
    await userEvent.click(screen.getByRole("combobox", { name: "Par enseignant" }));
    await userEvent.click(await screen.findByRole("option", { name: "Enseignant Maths" }));
    const sections = screen.getAllByRole("heading", { level: 3 });
    expect(sections.map((h) => h.textContent)).toEqual([
      expect.stringContaining("Enseignant Maths"),
    ]);
    expect(document.querySelectorAll('[data-change="teacher"]')).toHaveLength(2);
  });

  it("says when there is nothing to compare with", async () => {
    mockApi([
      { path: `${V}/v2/diff`, body: { version_id: "v2", against_id: null, changes: [] } },
      ...versionRoutes(),
    ]);

    renderWithProviders(<ChangesScreen establishmentId={E} versionId="v2" />);

    expect(await screen.findByText(/Rien à comparer/)).toBeInTheDocument();
  });

  it("lays the audience picker out right to left in Arabic", async () => {
    mockApi(versionRoutes());

    renderWithProviders(<ChangesScreen establishmentId={E} versionId="v2" />, { dir: "rtl" });

    const picker = await screen.findByRole("combobox", { name: "Par groupe" });
    expect(picker).toHaveAttribute("dir", "rtl");
  });
});
