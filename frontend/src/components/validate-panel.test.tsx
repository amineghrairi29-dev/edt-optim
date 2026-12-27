import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { mockApi, renderWithProviders } from "@/test/render";

import { ValidatePanel } from "./validate-panel";

describe("ValidatePanel", () => {
  it("runs validate and links each error to its row or to the settings", async () => {
    const { calls } = mockApi([
      {
        method: "POST",
        path: "/establishments/E1/validate",
        body: {
          valid: false,
          errors: [
            {
              code: "unknown_teacher",
              message: "lesson 'L1': unknown teacher 'T9'",
              entity: "lesson",
              id: "L1",
            },
            {
              code: "slot_outside_grid",
              message: "teacher 'T1': slot FRI 0 is outside the grid",
              entity: "teacher",
              id: "T1",
            },
            {
              code: "slot_outside_grid",
              message: "teacher 'T1': slot FRI 1 is outside the grid",
              entity: "teacher",
              id: "T1",
            },
            {
              code: "too_short",
              message: "grid.days: too short",
              entity: "grid",
              loc: ["grid", "days"],
            },
          ],
        },
      },
    ]);
    renderWithProviders(<ValidatePanel establishmentId="E1" />);
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));

    expect(await screen.findByText("4 problèmes à corriger")).toBeInTheDocument();
    expect(calls).toEqual([{ method: "POST", url: "/establishments/E1/validate", body: null }]);

    const links = within(screen.getByRole("dialog")).getAllByRole("link");
    expect(links.map((a) => a.getAttribute("href"))).toEqual([
      "/e/E1/lessons?highlight=L1",
      "/e/E1/teachers?highlight=T1",
      "/e/E1/settings",
    ]);
    expect(links[0]).toHaveTextContent("Cours L1");
    expect(links[0]).toHaveTextContent("Cet enseignant n'existe pas.");
    expect(links[1]).toHaveTextContent("× 2");
    expect(links[2]).toHaveTextContent("Au moins un élément est requis.");
  });

  it("leaves the focus to the row an error leads to, not to its button", async () => {
    mockApi([
      {
        method: "POST",
        path: "/establishments/E1/validate",
        body: {
          valid: false,
          errors: [
            {
              code: "slot_outside_grid",
              message: "teacher 'T1': slot FRI 0 is outside the grid",
              entity: "teacher",
              id: "T1",
            },
          ],
        },
      },
    ]);
    renderWithProviders(<ValidatePanel establishmentId="E1" />);
    const button = screen.getByRole("button", { name: "Vérifier" });

    // Closed with Escape: the focus goes back to "Vérifier", as Radix does.
    await userEvent.click(button);
    await screen.findByText("1 problème à corriger");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(button).toHaveFocus();

    // Closed by following an error: the page it opens focuses the row itself.
    await userEvent.click(button);
    await userEvent.click(await within(screen.getByRole("dialog")).findByRole("link"));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(button).not.toHaveFocus();
  });

  it("says so when the data is valid", async () => {
    mockApi([
      { method: "POST", path: "/establishments/E1/validate", body: { valid: true, errors: [] } },
    ]);
    renderWithProviders(<ValidatePanel establishmentId="E1" />);
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    expect(await screen.findByText(/Aucun problème/)).toBeInTheDocument();
  });

  it("explains when the API does not answer", async () => {
    mockApi([
      { method: "POST", path: "/establishments/E1/validate", status: 502, body: "Bad Gateway" },
    ]);
    renderWithProviders(<ValidatePanel establishmentId="E1" />);
    await userEvent.click(screen.getByRole("button", { name: "Vérifier" }));
    expect(await screen.findByText(/L'API ne répond pas/)).toBeInTheDocument();
  });
});
