import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ExcelPreview } from "@/api/client";
import { mockApi, renderWithProviders } from "@/test/render";

import { ExcelImport } from "./excel-import";

const COUNTS = {
  days: 5,
  periods: 4,
  teachers: 3,
  rooms: 2,
  sections: 2,
  groups: 2,
  subgroups: 0,
  subjects: 3,
  lessons: 6,
  unavailable: 6,
  avoid: 5,
};
const INSTANCE = { grid: { days: ["MON"], periods: [] }, teachers: [] } as unknown;
const SUMMARY = {
  replaced: false,
  teachers: 3,
  rooms: 2,
  sections: 2,
  groups: 2,
  subgroups: 0,
  subjects: 3,
  lessons: 6,
};
const PREVIEW_URL = "/establishments/E1/excel/preview";

function xlsx(name = "centre.xlsx", size = 10) {
  return new File([new Uint8Array(size)], name, {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
}

async function upload(file: File) {
  // applyAccept: false, so a refused extension still reaches the component.
  const user = userEvent.setup({ applyAccept: false });
  await user.upload(screen.getByLabelText("Fichier Excel (.xlsx)"), file);
  return user;
}

describe("ExcelImport", () => {
  it("offers the template and the export as downloads", () => {
    mockApi([]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);

    const template = screen.getByRole("link", { name: "Télécharger le modèle" });
    expect(template).toHaveAttribute("href", "/api/excel/template");
    expect(template).toHaveAttribute("download");
    expect(screen.getByRole("link", { name: "Exporter en Excel" })).toHaveAttribute(
      "href",
      "/api/establishments/E1/export.xlsx",
    );
  });

  it("lists every error with its sheet, row and column, and blocks the import", async () => {
    const preview: ExcelPreview = {
      valid: false,
      counts: COUNTS,
      errors: [
        {
          code: "excel_invalid_number",
          message: "whole number expected, got 'trente'",
          sheet: "Salles",
          row: 3,
          column: "C",
          header: "Capacité",
          value: "trente",
        },
        {
          code: "unknown_teacher",
          message: "lesson 'L1': unknown teacher 'T9'",
          sheet: "Cours",
          row: 4,
          column: "D",
          header: "Enseignant",
          entity: "lesson",
          id: "L1",
        },
        {
          code: "excel_missing_sheet",
          message: "sheet 'Groupes' is missing",
          sheet: "Groupes",
        },
      ],
      warnings: [],
    };
    const { calls } = mockApi([{ method: "POST", path: PREVIEW_URL, body: preview }]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);

    await upload(xlsx());

    expect(await screen.findByText("Aperçu : centre.xlsx")).toBeInTheDocument();
    expect(calls.map((c) => [c.method, c.url])).toEqual([["POST", PREVIEW_URL]]);
    const counts = screen.getByText("Enseignants").closest("div")!;
    expect(counts).toHaveTextContent("3");

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(
      "3 erreurs à corriger dans le fichier, puis déposez-le à nouveau",
    );
    const rows = within(alert).getAllByRole("row").slice(1);
    expect(
      rows.map((r) =>
        within(r)
          .getAllByRole("cell")
          .map((c) => c.textContent),
      ),
    ).toEqual([
      ["Salles", "3", "C · Capacité", "Nombre entier attendu : « trente »."],
      ["Cours", "4", "D · Enseignant", "Cet enseignant n'existe pas."],
      ["Groupes", "—", "—", "Feuille manquante."],
    ]);
    expect(screen.getByRole("button", { name: "Importer" })).toBeDisabled();
  });

  it("shows corrections as warnings that do not block, then imports", async () => {
    const preview: ExcelPreview = {
      valid: true,
      counts: COUNTS,
      errors: [],
      warnings: [
        {
          code: "excel_reference_case",
          message: "'t1' corrected to 'T1'",
          sheet: "Cours",
          row: 3,
          column: "D",
          header: "Enseignant",
          value: "t1",
          fixed: "T1",
        },
      ],
      instance: INSTANCE as ExcelPreview["instance"],
    };
    const { calls } = mockApi([
      { method: "POST", path: PREVIEW_URL, body: preview },
      { method: "POST", path: "/establishments/E1/excel/import", body: SUMMARY },
    ]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);
    const user = await upload(xlsx());

    expect(await screen.findByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
    expect(
      screen.getByText("1 correction automatique (n'empêche pas l'import)"),
    ).toBeInTheDocument();
    expect(screen.getByText("« t1 » corrigé en « T1 ».")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Importer" }));

    await waitFor(() => expect(screen.queryByText("Aperçu : centre.xlsx")).not.toBeInTheDocument());
    const write = calls.find((c) => c.url.startsWith("/establishments/E1/excel/import"));
    expect(write).toEqual({
      method: "POST",
      url: "/establishments/E1/excel/import?replace=false",
      body: { instance: INSTANCE, naming: {} },
    });
  });

  it("asks before replacing existing data", async () => {
    const preview: ExcelPreview = {
      valid: true,
      counts: COUNTS,
      errors: [],
      warnings: [],
      instance: INSTANCE as ExcelPreview["instance"],
    };
    const conflict = {
      type: "/problems/conflict",
      title: "Conflict",
      status: 409,
      detail: "the establishment already has data",
      errors: [],
    };
    const { calls } = mockApi([
      { method: "POST", path: PREVIEW_URL, body: preview },
      { method: "POST", path: "/establishments/E1/excel/import", status: 409, body: conflict },
    ]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);
    const user = await upload(xlsx());
    await user.click(await screen.findByRole("button", { name: "Importer" }));

    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Remplacer les données ?");
    await user.click(within(dialog).getByRole("button", { name: "Remplacer" }));

    expect(calls.filter((c) => c.url.startsWith("/establishments/E1/excel/import"))).toHaveLength(
      2,
    );
    expect(calls.at(-1)?.url).toBe("/establishments/E1/excel/import?replace=true");
  });

  it("refuses other files before sending them", async () => {
    const { calls } = mockApi([]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);

    await upload(xlsx("centre.csv"));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Fichier refuséSeuls les fichiers .xlsx sont acceptés",
    );

    await upload(xlsx("gros.xlsx", 5 * 1024 * 1024 + 1));
    expect(screen.getByRole("alert")).toHaveTextContent("Le fichier dépasse 5 Mo.");
    expect(calls).toEqual([]);
  });

  it("shows a file refused by the API", async () => {
    mockApi([
      {
        method: "POST",
        path: PREVIEW_URL,
        status: 422,
        body: {
          type: "/problems/invalid-file",
          title: "Invalid file",
          status: 422,
          detail: "the workbook cannot be read",
          errors: [{ code: "excel_unreadable", message: "the workbook cannot be read" }],
        },
      },
    ]);
    renderWithProviders(<ExcelImport establishmentId="E1" />);

    await upload(xlsx());

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Le fichier est abîmé ou illisible.",
    );
  });
});
