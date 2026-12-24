import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { python } from "./helpers/backend";

const FILL = resolve(__dirname, "helpers/fill-template.py");
const READ = resolve(__dirname, "helpers/read-export.py");

async function download(page: Page, path: string, click: () => Promise<void>) {
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 60_000 }), click()]);
  await file.saveAs(path);
  return file;
}

test("a rhythm with Q and a volume in hours, from Excel to the timetable and its PDF", async ({
  page,
}, testInfo) => {
  test.setTimeout(180_000);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E quinzaine ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();

  // The default rhythm table: the computed lines are marked.
  const semester = page.getByRole("form", { name: "Semestre et rythmes" });
  await expect(semester.getByText("calculé, à confirmer")).toHaveCount(3);
  await semester.getByLabel("Début du semestre").fill("2027-02-01");
  await semester.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Enregistré").first()).toBeVisible();

  // Excel: C1 "1+Q", C2 "42" hours.
  const template = testInfo.outputPath("modele.xlsx");
  await download(page, template, () =>
    page.getByRole("link", { name: "Télécharger le modèle" }).click(),
  );
  const filled = testInfo.outputPath("quinzaine.xlsx");
  execFileSync(python, [FILL, template, filled, "--fortnightly"]);
  await page.getByLabel("Fichier Excel (.xlsx)").setInputFiles(filled);
  await expect(page.getByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
  await page.getByRole("button", { name: "Importer" }).click();
  await expect(page.getByText(/Import terminé/)).toBeVisible();

  await page.getByRole("navigation").getByRole("link", { name: "Cours" }).click();
  await expect(page.getByRole("row", { name: /C1/ })).toContainText("1+Q");
  await expect(page.getByRole("row", { name: /C2/ })).toContainText("42 h · 1");

  // Generate: the Q session takes the top half of its cell, on week A.
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  const grid = page.getByRole("group", { name: /Emploi du temps : 1re année A/ });
  const q = grid.getByRole("article", { name: /Q · sem\. A/ });
  // C1 weekly, C1 every other week, C2 (42 h in 2-period sessions).
  await expect(grid.getByRole("article")).toHaveCount(3);
  await expect(q).toHaveCount(1);
  await expect(q.getByText("Q · sem. A")).toBeVisible();
  const weekly = grid.getByRole("article", { name: /Mathématiques, TD, Mme/ }).first();
  const qHeight = (await q.boundingBox())!.height;
  const cellHeight = (await weekly.boundingBox())!.height;
  expect(qHeight).toBeLessThan(cellHeight * 0.6);
  await page.screenshot({ path: testInfo.outputPath("quinzaine.png"), fullPage: true });

  // The PDF prints it the same way, with the score per week.
  const pdf = testInfo.outputPath("quinzaine.pdf");
  const group = page.getByText("Cette vue", { exact: true }).locator("..");
  await download(page, pdf, () => group.getByRole("button", { name: /PDF/ }).click());
  const summary = JSON.parse(execFileSync(python, [READ, pdf], { encoding: "utf8" })) as {
    text?: string[];
  };
  expect(summary.text?.[0]).toContain("Q · sem. A");
  expect(summary.text?.[0]).toContain("par semaine");
});
