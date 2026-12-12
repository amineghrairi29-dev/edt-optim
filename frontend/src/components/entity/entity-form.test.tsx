import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ErrorItem, TimeGrid } from "@/api/client";
import { GRID, renderWithProviders } from "@/test/render";

import { EntityForm, type FieldSpec } from "./entity-form";

const ROOM_FIELDS: FieldSpec[] = [
  { name: "id", kind: "text", required: true, createOnly: true },
  { name: "name", kind: "text", required: true },
  { name: "capacity", kind: "number", min: 1, required: true },
  { name: "slots", kind: "slots", states: ["unavailable"] },
];

function renderForm(errors: ErrorItem[], extra: Partial<Parameters<typeof EntityForm>[0]> = {}) {
  const onSubmit = vi.fn();
  renderWithProviders(
    <EntityForm
      mode="create"
      fields={ROOM_FIELDS}
      initial={{ id: "R1", name: "Salle 1", capacity: "30", unavailable: [] }}
      grid={GRID as unknown as TimeGrid}
      settingsHref="/e/E1/settings"
      errors={errors}
      pending={false}
      onSubmit={onSubmit}
      onCancel={() => undefined}
      {...extra}
    />,
  );
  return { onSubmit };
}

describe("EntityForm", () => {
  it("shows a 422 error on its field, linked with aria-describedby", () => {
    renderForm([
      {
        code: "greater_than",
        message: "capacity: Input should be greater than 0",
        loc: ["capacity"],
      },
    ]);
    const capacity = screen.getByLabelText("Capacité");
    expect(capacity).toHaveAttribute("aria-invalid", "true");
    expect(capacity).toHaveAccessibleDescription("La valeur doit être plus grande.");
    expect(screen.getByLabelText("Nom")).not.toHaveAttribute("aria-invalid");
  });

  it("shows a 409 duplicate id on the id field", () => {
    renderForm([
      { code: "duplicate_id", message: "room 'R1' already exists", entity: "room", id: "R1" },
    ]);
    expect(screen.getByLabelText("Identifiant")).toHaveAccessibleDescription(
      "Cet identifiant existe déjà.",
    );
  });

  it("puts a slot error under the slot grid", () => {
    renderForm([
      {
        code: "slot_outside_grid",
        message: "room 'R1': slot SAT 0 is outside the grid",
        entity: "room",
        id: "R1",
      },
    ]);
    expect(screen.getByRole("grid")).toHaveAccessibleDescription(/en dehors de la grille/);
  });

  it("lists what no field can show above the form", () => {
    renderForm([], { problemDetail: "the change conflicts with existing data" });
    const alert = screen.getByRole("alert");
    expect(within(alert).getByText("the change conflicts with existing data")).toBeInTheDocument();
  });

  it("hides the id when editing and submits the values", async () => {
    const { onSubmit } = renderForm([], { mode: "edit" });
    expect(screen.queryByLabelText("Identifiant")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Lundi, 08:30/ }));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ unavailable: [{ day: "MON", period: 0 }] }),
    );
  });

  it("points to the settings when there is no grid", () => {
    renderForm([], { grid: null });
    expect(screen.getByRole("link", { name: "Ouvrir les paramètres" })).toHaveAttribute(
      "href",
      "/e/E1/settings",
    );
  });
});
