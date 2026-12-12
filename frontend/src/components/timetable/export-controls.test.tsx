import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ExportJob } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";

import { ExportControls } from "./export-controls";

const JOB: ExportJob = {
  id: "X1",
  establishment_id: "E1",
  solve_id: "R1",
  status: "queued",
  format: "pdf",
  view: "group",
  locale: "fr",
  pages: 1,
  file_name: "edt-groupe-G1.pdf",
  size: null,
  error: null,
};
const START = "/establishments/E1/solves/R1/exports";

let clicked: { href: string; download: string }[];

beforeEach(() => {
  clicked = [];
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    clicked.push({ href: this.getAttribute("href") ?? "", download: this.download });
  });
});
afterEach(() => vi.restoreAllMocks());

function renderControls() {
  renderWithProviders(
    <ExportControls establishmentId="E1" runId="R1" view={{ kind: "group", id: "G1" }} />,
  );
  return userEvent.setup();
}

describe("ExportControls", () => {
  it("exports the group on screen as a PDF, then downloads it", async () => {
    const { calls } = mockApi([
      { method: "POST", path: START, status: 202, body: JOB },
      { path: "/establishments/E1/exports/X1", body: { ...JOB, status: "done", size: 1200 } },
    ]);
    const user = renderControls();

    await user.click(screen.getByRole("button", { name: "Exporter « Cette vue » en PDF" }));

    await vi.waitFor(() => expect(clicked).toHaveLength(1));
    expect(clicked[0]).toEqual({
      href: "/api/establishments/E1/exports/X1/file",
      download: "edt-groupe-G1.pdf",
    });
    expect(calls[0]).toEqual({
      method: "POST",
      url: START,
      body: { format: "pdf", view: "group", ids: ["G1"], locale: "fr" },
    });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("exports all the groups as a workbook", async () => {
    const done = { ...JOB, status: "done", format: "xlsx", file_name: "edt-groupes.xlsx" };
    const { calls } = mockApi([{ method: "POST", path: START, status: 202, body: done }]);
    const user = renderControls();

    const all = screen.getByText("Tous les groupes").parentElement!;
    await user.click(within(all).getByRole("button", { name: /Excel/ }));

    await vi.waitFor(() => expect(clicked).toHaveLength(1));
    expect(clicked[0]?.download).toBe("edt-groupes.xlsx");
    expect(calls[0]?.body).toEqual({ format: "xlsx", view: "group", ids: null, locale: "fr" });
  });

  it("says when the export failed", async () => {
    mockApi([{ method: "POST", path: START, status: 202, body: { ...JOB, status: "failed" } }]);
    const user = renderControls();

    await user.click(screen.getByRole("button", { name: "Exporter « Cette vue » en PDF" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("L'export a échoué. Réessayez.");
    expect(clicked).toEqual([]);
  });

  it("translates an API refusal", async () => {
    mockApi([
      {
        method: "POST",
        path: START,
        status: 409,
        body: {
          type: "/problems/conflict",
          title: "Conflict",
          status: 409,
          detail: "this solve has no timetable to export",
          errors: [{ code: "no_timetable", message: "no timetable", entity: "solve", id: "R1" }],
        },
      },
    ]);
    const user = renderControls();

    await user.click(screen.getByRole("button", { name: "Exporter « Cette vue » en Excel" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Cette génération n'a pas d'emploi du temps à exporter.",
    );
  });

  it("disables every button while a file is being prepared", async () => {
    mockApi([
      { method: "POST", path: START, status: 202, body: JOB },
      { path: "/establishments/E1/exports/X1", body: { ...JOB, status: "running" } },
    ]);
    const user = renderControls();

    await user.click(screen.getByRole("button", { name: "Exporter « Cette vue » en PDF" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Préparation du fichier…");
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  });
});
