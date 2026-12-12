import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { python } from "./helpers/backend";

const MINI = resolve(__dirname, "../../data/samples/mini.json");
const READ = resolve(__dirname, "helpers/read-export.py");

type Summary = { pages?: number; text?: string[]; sheets?: string[]; rtl?: boolean[] };

/** Clicks an export button, waits for the download and reads the file back. */
async function exported(page: Page, scope: string, format: "PDF" | "Excel", path: string) {
  const group = page.getByText(scope, { exact: true }).locator("..");
  const [file] = await Promise.all([
    page.waitForEvent("download", { timeout: 60_000 }),
    group.getByRole("button", { name: new RegExp(format) }).click(),
  ]);
  await file.saveAs(path);
  const summary = JSON.parse(execFileSync(python, [READ, path], { encoding: "utf8" })) as Summary;
  return { name: file.suggestedFilename(), summary };
}

test("export the timetable as PDF and Excel, in French and in Arabic", async ({
  page,
  context,
}, testInfo) => {
  test.setTimeout(240_000);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E export ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });

  // The group on screen, as a one-page PDF.
  const pdf = await exported(page, "Cette vue", "PDF", testInfo.outputPath("groupe.pdf"));
  expect(pdf.name).toBe("edt-groupe-G1.pdf");
  expect(pdf.summary.pages).toBe(1);
  expect(pdf.summary.text?.[0]).toContain("Groupe 1");
  expect(pdf.summary.text?.[0]).toContain("Mathématiques");

  // Every group, as a workbook: one sheet each.
  const xlsx = await exported(page, "Tous les groupes", "Excel", testInfo.outputPath("g.xlsx"));
  expect(xlsx.name).toBe("edt-groupes.xlsx");
  expect(xlsx.summary.sheets).toEqual(["Groupe 1", "Groupe 2"]);

  // In Arabic: every teacher, one PDF page each, right to left.
  await context.addCookies([{ name: "NEXT_LOCALE", value: "ar", url: page.url() }]);
  await page.reload();
  await page.getByText("الأستاذ", { exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await page.screenshot({ path: testInfo.outputPath("arabic.png"), fullPage: true });
  const ar = await exported(page, "كلّ الأساتذة", "PDF", testInfo.outputPath("ar.pdf"));
  expect(ar.name).toBe("edt-enseignants-ar.pdf");
  expect(ar.summary.pages).toBe(3);
  expect(ar.summary.text?.[0]).toContain("جدول الأوقات");
  expect(ar.summary.text?.[0]).toContain("الإثنين");
});
