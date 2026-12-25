import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";
import { E } from "@/test/timetable-fixtures";
import { TERM } from "@/test/version-fixtures";

import { TermDialog } from "./term-dialog";

const TERMS = `/establishments/${E}/terms`;

function pick(input: HTMLElement, value: string) {
  fireEvent.change(input, { target: { value } });
}

describe("TermDialog", () => {
  it("edits the dates and the holiday weeks, stored as Mondays", async () => {
    const term = { ...TERM, ends_on: "2026-01-16", holiday_weeks: ["2025-10-27"] };
    const { calls } = mockApi([
      { method: "PATCH", path: `${TERMS}/${term.id}`, body: { ...term } },
    ]);

    renderWithProviders(
      <TermDialog establishmentId={E} term={term} open onOpenChange={() => {}} />,
    );

    const dialog = await screen.findByRole("dialog", { name: "Modifier « 2025-2026 S1 »" });
    const list = within(dialog).getByRole("list", { name: "Semaines de vacances" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.dataset.holiday),
    ).toEqual(["2025-10-27"]);

    // A Wednesday becomes the Monday of its week; the same week twice is kept once.
    const day = within(dialog).getByLabelText("Semaines de vacances", { selector: "input" });
    pick(day, "2025-12-24");
    await userEvent.click(within(dialog).getByRole("button", { name: "Ajouter" }));
    pick(day, "2025-12-26");
    await userEvent.click(within(dialog).getByRole("button", { name: "Ajouter" }));
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.dataset.holiday),
    ).toEqual(["2025-10-27", "2025-12-22"]);

    await userEvent.click(
      within(dialog).getByRole("button", { name: /Retirer la semaine du 27 octobre 2025/ }),
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")!.body).toEqual({
      label: "2025-2026 S1",
      starts_on: "2025-09-15",
      ends_on: "2026-01-16",
      holiday_weeks: ["2025-12-22"],
    });
  });

  it("shows why the server refuses a holiday week", async () => {
    mockApi([
      {
        method: "POST",
        path: TERMS,
        status: 422,
        body: {
          title: "Unprocessable",
          detail: "invalid term",
          status: 422,
          errors: [
            {
              loc: ["body", "holiday_weeks", 0],
              msg: "outside the term",
              type: "value_error",
              code: "holiday_outside_term",
            },
          ],
        },
      },
    ]);

    renderWithProviders(<TermDialog establishmentId={E} open onOpenChange={() => {}} />);

    const dialog = await screen.findByRole("dialog", { name: "Nouveau semestre" });
    expect(within(dialog).getByText("Aucune vacance.")).toBeInTheDocument();
    await userEvent.type(within(dialog).getByLabelText("Libellé"), "S2");
    pick(within(dialog).getByLabelText("Début (facultatif)"), "2026-02-02");
    pick(
      within(dialog).getByLabelText("Semaines de vacances", { selector: "input" }),
      "2026-08-05",
    );
    await userEvent.click(within(dialog).getByRole("button", { name: "Ajouter" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Créer le semestre" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "Une semaine de vacances est en dehors du semestre.",
    );
  });
});
