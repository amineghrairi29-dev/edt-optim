import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

/** A new establishment holding mini.json; returns its id. */
async function establishmentWithMini(page: Page): Promise<string> {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E génération ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  const id = /\/e\/([^/]+)\//.exec(page.url())?.[1];
  if (!id) throw new Error(`no establishment id in ${page.url()}`);
  return id;
}

/** Status pill of the run shown (the history table, below, repeats the statuses). */
const shownStatus = (page: Page) => page.locator("[data-status]").first();

test("generate a timetable with a real worker, then read it every way", async ({ page }) => {
  const establishment = await establishmentWithMini(page);
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await expect(page.getByText(/Aucun emploi du temps pour l'instant/)).toBeVisible();

  // Generate (fast): the worker solves mini.json in well under a second.
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page).toHaveURL(/\?run=/);
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  await expect(shownStatus(page)).toHaveText("Optimal");
  await expect(page.getByRole("status", { name: "Score" })).toHaveText(/^\d+$/);
  await expect(page.getByRole("button", { name: "Générer" })).toBeEnabled();

  // The SSE stream goes through the Next.js rewrite uncompressed (gzip would buffer it).
  const runId = new URL(page.url()).searchParams.get("run");
  const events = await page.request.get(
    `/api/establishments/${establishment}/solves/${runId}/events`,
    { headers: { "Accept-Encoding": "gzip, deflate, br" } },
  );
  expect(events.headers()["content-type"]).toContain("text/event-stream");
  expect(events.headers()["content-encoding"]).toBeUndefined();
  expect(await events.text()).toContain("event: final");

  // Group view: G1 has L1 ×2, L2 ×2 and the double L3.
  const group = page.getByRole("group", { name: "Emploi du temps : Groupe 1" });
  await expect(group.getByRole("article")).toHaveCount(5);

  // Teacher and room views.
  await page.getByText("Enseignant", { exact: true }).click();
  await expect(
    page.getByRole("group", { name: "Emploi du temps : Enseignant Maths" }).getByRole("article"),
  ).toHaveCount(4);
  await page.getByText("Salle", { exact: true }).click();
  await expect(
    page.getByRole("group", { name: "Emploi du temps : Salle 1" }).getByRole("article"),
  ).toHaveCount(8);

  // Score report: every teacher comes at least one day, so this criterion always has
  // penalties. One of them switches to its teacher and points out the sessions.
  const report = page.getByRole("region", { name: "Rapport de score" });
  await report.getByText("Jours de présence des enseignants").click();
  const penalty = report.getByRole("button", { name: /jour de présence/ }).first();
  await penalty.click();
  await expect(penalty).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("group", { name: /^Emploi du temps : Enseignant/ })).toBeVisible();
  await expect(page.locator("[data-highlighted]").first()).toBeVisible();

  // A second generation, then the history shows both; the first one can be shown again.
  await page.getByRole("button", { name: "Générer" }).click();
  const history = page.getByRole("table", { name: "Historique" });
  await expect(history.getByRole("row")).toHaveCount(3, { timeout: 60_000 }); // header + 2
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  const firstRun = history.getByRole("row").nth(2);
  await firstRun.getByRole("button", { name: "Afficher" }).click();
  await expect(page).toHaveURL(new RegExp(`run=${runId}`));
  await expect(firstRun.getByRole("button", { name: "Affiché" })).toBeDisabled();
});
