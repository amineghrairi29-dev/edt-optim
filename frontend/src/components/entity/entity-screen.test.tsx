import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { keys } from "@/api/queries";
import { navigation } from "@/test/navigation";
import { GRID, mockApi, renderWithProviders } from "@/test/render";

import { EntityScreen } from "./entity-screen";

const TEACHERS = [
  { id: "T1", name: "Mme Ben Salah", unavailable: [{ day: "MON", period: 0 }], avoid: [] },
  { id: "T2", name: "M. Trabelsi", unavailable: [], avoid: [] },
];

const BASE = [
  { path: "/establishments/E1/teachers", body: TEACHERS },
  { path: "/establishments/E1/grid", body: GRID },
];

describe("EntityScreen", () => {
  it("shows a reader the rows without any way to change them", async () => {
    mockApi([
      ...BASE,
      { path: "/establishments/E1", body: { id: "E1", name: "C", role: "reader" } },
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);

    expect(await screen.findByText("Mme Ben Salah")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Nouvel enseignant/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Modifier|Supprimer/ })).not.toBeInTheDocument();
  });

  it("lists the rows with their slot summary", async () => {
    mockApi(BASE);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);
    const row = (await screen.findByText("Mme Ben Salah")).closest("tr")!;
    expect(within(row).getByText("1 indisponible")).toBeInTheDocument();
    expect(screen.getByText("2 lignes")).toBeInTheDocument();
  });

  it("shows a Zellige empty state", async () => {
    mockApi([{ path: "/establishments/E1/teachers", body: [] }, BASE[1]!]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);
    expect(await screen.findByText("Aucun enseignant. Ajoutez le premier.")).toBeInTheDocument();
  });

  it("highlights the row named by ?highlight and marks rows in error after validate", async () => {
    mockApi(BASE);
    navigation.search = new URLSearchParams("highlight=T2");
    const { client } = renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);
    client.setQueryData(keys.validation("E1"), {
      valid: false,
      errors: [{ code: "slot_outside_grid", message: "x", entity: "teacher", id: "T2" }],
    });
    const row = (await screen.findByText("M. Trabelsi")).closest("tr")!;
    await waitFor(() => expect(row).toHaveFocus());
    expect(row).toHaveAttribute("data-highlighted", "true");
    expect(row).toHaveAttribute("data-invalid", "true");
    expect(within(row).getByText(/en dehors de la grille/)).toBeInTheDocument();
    expect(screen.getByText("Mme Ben Salah").closest("tr")).not.toHaveAttribute("data-invalid");
  });

  it("puts a 409 duplicate id from the API on the id field", async () => {
    const { calls } = mockApi([
      ...BASE,
      {
        method: "POST",
        path: "/establishments/E1/teachers",
        status: 409,
        body: {
          type: "/problems/conflict",
          title: "Conflict",
          status: 409,
          detail: "teacher 'T1' already exists",
          errors: [
            {
              code: "duplicate_id",
              message: "teacher 'T1' already exists",
              entity: "teacher",
              id: "T1",
            },
          ],
        },
      },
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);
    await userEvent.click(await screen.findByRole("button", { name: "Nouvel enseignant" }));
    const dialog = screen.getByRole("dialog");
    await userEvent.type(within(dialog).getByLabelText("Identifiant"), "T1");
    await userEvent.type(within(dialog).getByLabelText("Nom"), "Doublon");
    await userEvent.click(within(dialog).getByRole("button", { name: "Créer" }));

    const id = await within(dialog).findByLabelText("Identifiant");
    await waitFor(() => expect(id).toHaveAttribute("aria-invalid", "true"));
    expect(id).toHaveAccessibleDescription(/Cet identifiant existe déjà/);
    expect(calls.at(-1)).toEqual({
      method: "POST",
      url: "/establishments/E1/teachers",
      body: { id: "T1", name: "Doublon", unavailable: [], avoid: [] },
    });
  });

  it("shows a refused delete (in use) on its row", async () => {
    mockApi([
      ...BASE,
      {
        method: "DELETE",
        path: "/establishments/E1/teachers/T1",
        status: 409,
        body: {
          type: "/problems/conflict",
          title: "Conflict",
          status: 409,
          detail: "teacher 'T1' is used by lessons L1",
          errors: [
            {
              code: "in_use",
              message: "teacher 'T1' is used by lessons L1",
              entity: "teacher",
              id: "T1",
            },
          ],
        },
      },
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);
    await userEvent.click(await screen.findByRole("button", { name: "Supprimer T1" }));
    await userEvent.click(
      within(screen.getByRole("alertdialog")).getByRole("button", { name: "Supprimer" }),
    );
    const row = screen.getByText("Mme Ben Salah").closest("tr")!;
    await waitFor(() => expect(row).toHaveAttribute("data-invalid", "true"));
    expect(within(row).getByText(/encore utilisé par des cours/)).toBeInTheDocument();
  });

  it("lets the user choose a subject's colour, saying which ones are used", async () => {
    const { calls } = mockApi([
      {
        path: "/establishments/E1/subjects",
        body: [
          { id: "MATH", name: "Mathématiques", room_kind: "standard" },
          { id: "FR", name: "Français", room_kind: "standard" },
          { id: "INFO", name: "Informatique", room_kind: "lab_info" },
        ],
      },
      {
        path: "/establishments/E1/subject-colours",
        body: { MATH: "cobalt", FR: "cobalt", INFO: "sky", OLD: "saffron" },
      },
      {
        method: "PUT",
        path: "/establishments/E1/subjects/MATH/colour",
        body: { subject_id: "MATH", colour: "saffron" },
      },
      BASE[1]!,
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="subjects" />);

    const picker = await screen.findByRole("combobox", { name: "Couleur de Mathématiques" });
    await waitFor(() => expect(picker).toHaveTextContent("Cobalt"));
    await userEvent.click(picker);

    const option = (name: string) => screen.getByRole("option", { name: new RegExp(`^${name}`) });
    expect(option("Cobalt")).toHaveTextContent("déjà utilisée : Français");
    expect(option("Ciel")).toHaveTextContent("déjà utilisée : Informatique");
    // OLD is a deleted subject: its colour is free again.
    expect(option("Safran")).toHaveTextContent("libre");
    await userEvent.click(option("Safran"));

    await waitFor(() =>
      expect(calls).toContainEqual({
        method: "PUT",
        url: "/establishments/E1/subjects/MATH/colour",
        body: { colour: "saffron" },
      }),
    );
    expect(
      await screen.findByRole("combobox", { name: "Couleur de Mathématiques" }),
    ).toHaveTextContent("Safran");
    expect(screen.getByText("Mathématiques").previousElementSibling).toHaveAttribute(
      "data-tile",
      "saffron",
    );
  });

  it("adds a sentence's unavailability to the teacher, after it is validated", async () => {
    const { calls } = mockApi([
      ...BASE,
      {
        method: "POST",
        path: "/establishments/E1/nlp/interpretations",
        body: {
          id: "i1",
          target: "unavailability",
          status: "succeeded",
          sentence: "Mme Ben Salah absente lundi",
          sent: null,
          provider: "rules",
          model: null,
          result: {
            changes: [
              {
                type: "teacher_unavailable",
                label: null,
                teacher_id: "T1",
                slots: [{ day: "MON", period: null }],
              },
            ],
            questions: [],
          },
          error: null,
          decisions: null,
          created_at: "2026-12-27T10:00:00Z",
          finished_at: "2026-12-27T10:00:00Z",
        },
      },
      { method: "PATCH", path: "/establishments/E1/teachers/T1", body: TEACHERS[0] },
      { method: "PUT", path: "/establishments/E1/nlp/interpretations/i1/decisions", body: {} },
    ]);
    renderWithProviders(<EntityScreen establishmentId="E1" kind="teachers" />);

    await userEvent.type(
      await screen.findByLabelText("Contrainte en une phrase"),
      "Mme Ben Salah absente lundi",
    );
    await userEvent.click(screen.getByRole("button", { name: "Lire la phrase" }));
    const card = await screen.findByRole("region", { name: "Ce qui a été compris" });
    expect(card).toHaveTextContent("Mme Ben Salah indisponible : Lundi");
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);

    await userEvent.click(within(card).getByRole("button", { name: /^Valider :/ }));
    await userEvent.click(within(card).getByRole("button", { name: "Enregistrer 1 changement" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
        unavailable: [
          { day: "MON", period: 0 },
          { day: "MON", period: 1 },
        ],
        avoid: [],
      }),
    );
  });
});
