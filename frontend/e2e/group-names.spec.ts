import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { python } from "./helpers/backend";

const FILL = resolve(__dirname, "helpers/fill-groups.py");

test("group names: confirm a spelling, refuse a section, both remembered", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E Noms ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();

  const template = testInfo.outputPath("modele.xlsx");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Télécharger le modèle" }).click(),
  ]);
  await download.saveAs(template);
  const workbook = testInfo.outputPath("groupes.xlsx");
  execFileSync(python, [FILL, template, workbook]);

  const input = page.getByLabel("Fichier Excel (.xlsx)");
  await input.setInputFiles(workbook);
  const step = page.getByRole("region", { name: "Noms des groupes" });
  await expect(step).toContainText("« 1fin_24 » = 1 Fin 24 (1Fin24)");
  // The two rules disagree: both are shown, with their reasons.
  await expect(step).toContainText("ne proposent pas la même section");
  await expect(step.getByRole("radio", { name: /3Logi1\s*partagent 1 cours/ })).toBeVisible();
  await expect(step.getByRole("radio", { name: /1Fin24\s*même niveau et filière/ })).toBeVisible();
  const importButton = page.getByRole("button", { name: "Importer" });
  await expect(importButton).toBeDisabled();

  await page.getByRole("button", { name: "Confirmer la proposition sûre" }).click();
  await step.getByRole("radio", { name: "Aucune de ces sections" }).check();
  await page.getByRole("button", { name: "Appliquer les choix" }).click();
  await expect(page.getByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
  await importButton.click();
  await expect(page.getByText(/Import terminé/)).toBeVisible();

  // The decisions are remembered.
  const memory = page.getByRole("table").filter({ hasText: "Orthographe" });
  await expect(memory.getByRole("row", { name: /Orthographe/ })).toContainText(
    "Acceptée« 1 fin 24 » → 1 fin 24",
  );
  // "None of these sections": both sides of the conflict are refused.
  const refused = memory.getByRole("row", { name: /Section/ });
  await expect(refused).toHaveCount(2);
  await expect(refused.filter({ hasText: "Refusée" })).toHaveCount(2);

  // Second import of the same file: the spelling is applied and marked as remembered,
  // the refused section is not proposed again.
  await input.setInputFiles(workbook);
  await expect(page.getByText("Aperçu : groupes.xlsx")).toBeVisible();
  await expect(step.getByText("Mémorisé", { exact: true })).toBeVisible();
  await expect(step.getByRole("radio", { name: "Confirmer" })).toBeChecked();
  await expect(step).not.toContainText("Sections proposées");
  await expect(page.getByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
  await expect(importButton).toBeEnabled();
});
