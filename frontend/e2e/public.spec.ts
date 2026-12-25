import { resolve } from "node:path";

import { devices, expect, test, type Page } from "@playwright/test";

const NESTED = resolve(__dirname, "../../data/samples/mini-nested.json");

/** ISO date of a day shifted from the Monday of this week, in Tunis (UTC+1) like the API. */
function fromMonday(days: number): string {
  const day = new Date(Date.now() + 3_600_000);
  day.setUTCHours(12, 0, 0, 0);
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7) + days);
  return day.toISOString().slice(0, 10);
}

async function publish(page: Page, n: number) {
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Publier la v${n}` });
  await dialog.getByRole("button", { name: `Publier la v${n}` }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator("[data-version-status]").first()).toHaveText("Publiée");
}

test("students read the published timetable of their group without an account", async ({
  page,
  browser,
  baseURL,
}) => {
  // The administration: a timetable, a term with a holiday week, a publication.
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E public ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(NESTED);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });

  // Started two weeks ago, last week off: this week is the second teaching week, B.
  await page.getByRole("link", { name: "Créer une version" }).click();
  await page.getByRole("button", { name: "Nouveau semestre" }).click();
  const term = page.getByRole("dialog", { name: "Nouveau semestre" });
  await term.getByLabel("Libellé").fill("2026-2027 S1");
  await term.getByLabel("Début (facultatif)").fill(fromMonday(-14));
  await term.getByLabel("Fin (facultative)").fill(fromMonday(20 * 7 + 4));
  await term
    .locator('input[type="date"]')
    .nth(2)
    .fill(fromMonday(-7 + 2));
  await term.getByRole("button", { name: "Ajouter" }).click();
  await expect(term.locator(`[data-holiday="${fromMonday(-7)}"]`)).toBeVisible();
  await term.getByRole("button", { name: "Créer le semestre" }).click();
  await page
    .getByRole("dialog", { name: "Nouveau brouillon" })
    .getByRole("button", { name: "Créer le brouillon" })
    .click();
  await expect(page.getByRole("heading", { name: "v1" })).toBeVisible();
  await publish(page, 1);

  await page.getByRole("navigation").getByRole("link", { name: "Paramètres" }).click();
  await page.getByRole("button", { name: "Créer le lien public" }).click();
  const url = page.locator("[data-public-url]");
  await expect(url).toContainText("/p/");
  const path = new URL((await url.textContent())!).pathname;

  // A student's phone: no session, nothing shared with the administration.
  const phone = await browser.newContext({
    ...devices["Pixel 7"],
    baseURL,
    locale: "fr-FR",
    storageState: { cookies: [], origins: [] },
  });
  const student = await phone.newPage();
  const response = await student.goto(path);
  expect(response!.headers()["x-robots-tag"]).toContain("noindex");
  await expect(student.getByRole("heading", { name: "Votre groupe" })).toBeVisible();
  await student.getByRole("button", { name: "Groupe 1" }).click();
  await student.getByRole("button", { name: "G1 A" }).click();
  const heading = student.getByRole("heading", { name: /Groupe 1\s*·\s*G1 A/ });
  await expect(heading).toBeVisible();
  await expect(student.getByText("Cette semaine · Semaine B")).toBeVisible();
  await expect(student.locator("[data-changes]")).toHaveCount(0);

  // The calendar of the subgroup: one event per dated session.
  const webcal = await student
    .getByRole("link", { name: "S'abonner au calendrier" })
    .getAttribute("href");
  const feed = new URL(webcal!.replace(/^webcal:/, "http:"));
  const ics = await phone.request.get(feed.pathname + feed.search);
  expect(ics.ok()).toBe(true);
  expect(ics.headers()["content-type"]).toContain("text/calendar");
  expect(await ics.text()).toContain("BEGIN:VEVENT");
  const robots = await phone.request.get("/robots.txt");
  expect(await robots.text()).toContain("Disallow: /p/");

  // The choice stays on the phone; the page also reads right to left in Arabic.
  await student.reload();
  await expect(heading).toBeVisible();
  await student.locator('button[lang="ar"]').click();
  await expect(student.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(heading).toBeVisible();
  await student.locator('button[lang="fr"]').click();
  await expect(student.locator("html")).toHaveAttribute("dir", "ltr");

  // A second publication: the group sees what changed since the first.
  await page.getByRole("navigation").getByRole("link", { name: "Versions" }).click();
  await page.getByRole("list", { name: "Versions" }).getByRole("link").first().click();
  await page.getByRole("button", { name: "Réviser" }).click();
  await expect(page.getByRole("heading", { name: "v2" })).toBeVisible();
  await publish(page, 2);
  await student.reload();
  await expect(student.locator("[data-changes]")).toContainText("Ce qui a changé");

  // A new link: the old one, and the codes printed with it, stop working.
  await page.getByRole("navigation").getByRole("link", { name: "Paramètres" }).click();
  await page.getByRole("button", { name: "Régénérer" }).click();
  await page
    .getByRole("alertdialog", { name: "Régénérer le lien ?" })
    .getByRole("button", { name: "Régénérer" })
    .click();
  await expect(url).not.toContainText(path);
  await student.reload();
  await expect(
    student.getByText("Cette page n'existe pas ou n'est plus disponible."),
  ).toBeVisible();
  await phone.close();
});
