import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { python } from "./helpers/backend";

const FILL = resolve(__dirname, "helpers/fill-template.py");

async function download(page: Page, link: string, path: string) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: link }).click(),
  ]);
  await file.saveAs(path);
  return file;
}

test("download the template, fill it, fix an error, import and see the data", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E Excel ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();

  // The template comes from the API, through the /api rewrite.
  const template = testInfo.outputPath("modele.xlsx");
  const file = await download(page, "Télécharger le modèle", template);
  expect(file.suggestedFilename()).toBe("modele-edt-optim.xlsx");

  // First attempt: one capacity is not a number. Nothing can be imported.
  const broken = testInfo.outputPath("rempli-erreur.xlsx");
  execFileSync(python, [FILL, template, broken, "--error"]);
  const input = page.getByLabel("Fichier Excel (.xlsx)");
  await input.setInputFiles(broken);
  const preview = page.getByRole("region", { name: "Aperçu : rempli-erreur.xlsx" });
  const errors = preview.getByRole("alert");
  await expect(errors).toContainText("1 erreur à corriger");
  await expect(errors.getByRole("row", { name: /Salles/ })).toContainText(
    /Salles\s*3\s*C · Capacité\s*Nombre entier attendu : « trente »/,
  );
  await expect(page.getByRole("button", { name: "Importer" })).toBeDisabled();

  // Fixed file: valid, the corrections are listed, then imported.
  const fixed = testInfo.outputPath("rempli.xlsx");
  execFileSync(python, [FILL, template, fixed]);
  await input.setInputFiles(fixed);
  await expect(page.getByText("Aperçu : rempli.xlsx")).toBeVisible();
  await expect(page.getByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
  await expect(page.getByText("2 corrections automatiques", { exact: false })).toBeVisible();
  await expect(page.getByText("« t1 » corrigé en « T1 ».")).toBeVisible();
  await expect(page.getByText("Type de salle « Labo Info » lu comme « labo_info ».")).toBeVisible();
  await page.getByRole("button", { name: "Importer" }).click();
  await expect(
    page.getByText(/Import terminé : 2 enseignants, 2 salles, 1 sections, 1 groupes/),
  ).toBeVisible();

  // The data is there.
  await page.getByRole("navigation").getByRole("link", { name: "Enseignants" }).click();
  await expect(page.getByRole("row", { name: /Mme Ben Salah/ })).toContainText("T1");
  await expect(page.getByRole("row", { name: /M\. Trabelsi/ })).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Cours" }).click();
  await expect(page.getByRole("row", { name: /C1/ })).toBeVisible();

  // And the export uses the same layout.
  await page.getByRole("navigation").getByRole("link", { name: "Paramètres" }).click();
  const exported = await download(page, "Exporter en Excel", testInfo.outputPath("export.xlsx"));
  expect(exported.suggestedFilename()).toMatch(/\.xlsx$/);
});
