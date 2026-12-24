import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { SemesterSettings } from "@/api/client";
import { DEFAULT_RHYTHMS } from "@/lib/rhythm";
import { mockApi, renderWithProviders } from "@/test/render";

import { SemesterForm } from "./semester-form";

const SEMESTER: SemesterSettings = {
  weeks: 14,
  period_hours: 1.5,
  start: null,
  rhythms: [...DEFAULT_RHYTHMS],
};

function show() {
  const api = mockApi([{ method: "PUT", path: "/establishments/E1/semester", body: SEMESTER }]);
  renderWithProviders(
    <SemesterForm establishmentId="E1" semester={SEMESTER} defaults={DEFAULT_RHYTHMS} />,
  );
  return api;
}

describe("semester settings", () => {
  it("marks the computed lines of the rhythm table", () => {
    show();

    const lines = screen.getAllByRole("row").slice(1);
    expect(lines.map((row) => row.querySelector("input")?.value)).toEqual([
      "7",
      "10,5",
      "14",
      "21",
      "31,5",
      "42",
      "63",
    ]);
    const computed = lines.filter((row) => within(row).queryByText("calculé, à confirmer"));
    expect(computed.map((row) => row.querySelector("input")?.value)).toEqual([
      "10,5",
      "31,5",
      "63",
    ]);
  });

  it("saves the first day, the table and its marks", async () => {
    const user = userEvent.setup();
    const { calls } = show();

    await user.type(screen.getByLabelText("Début du semestre"), "2027-02-01");
    await user.click(screen.getByRole("checkbox", { name: "Ligne 2 · À confirmer" }));
    await user.click(screen.getByRole("button", { name: "Retirer la ligne 63 h" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(calls.at(-1)?.method).toBe("PUT"));
    const body = calls.at(-1)?.body as SemesterSettings;
    expect(body.start).toBe("2027-02-01");
    expect(body.rhythms.map((r) => r.volume_h)).toEqual([7, 10.5, 14, 21, 31.5, 42]);
    expect(body.rhythms[1]).toEqual({
      volume_h: 10.5,
      sessions_per_week: 0,
      fortnightly_sessions: 1,
      to_confirm: false,
    });
  });

  it("refuses a rhythm it cannot read, without calling the API", async () => {
    const user = userEvent.setup();
    const { calls } = show();

    const rhythm = screen.getByRole("textbox", { name: "Ligne 1 · Rythme" });
    await user.clear(rhythm);
    await user.type(rhythm, "Q+1");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Rythme attendu : 2, Q, 1+Q.");
    expect(rhythm).toHaveAttribute("aria-invalid", "true");
    expect(calls.filter((c) => c.method === "PUT")).toEqual([]);
  });
});
