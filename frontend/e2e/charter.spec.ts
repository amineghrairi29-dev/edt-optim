import { resolve } from "node:path";

import { devices, expect, test } from "@playwright/test";

import { ADMIN_STATE } from "./helpers/accounts";
import { tilesPng } from "./helpers/png";

const NESTED = resolve(__dirname, "../../data/samples/mini-nested.json");
const LOGO = tilesPng([
  [0, 105, 180],
  [51, 170, 207],
  [240, 144, 40],
]);

test("an establishment's charter is in the first HTML, without JavaScript", async ({
  page,
  browser,
  baseURL,
}) => {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E charte ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  const admin = new URL(page.url()).pathname.replace(/\/settings$/, "");

  // The public pages exist once a timetable is published.
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(NESTED);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("link", { name: "Créer une version" }).click();
  await page.getByRole("button", { name: "Nouveau semestre" }).click();
  const term = page.getByRole("dialog", { name: "Nouveau semestre" });
  await term.getByLabel("Libellé").fill("2026-2027 S1");
  await term.getByRole("button", { name: "Créer le semestre" }).click();
  await page
    .getByRole("dialog", { name: "Nouveau brouillon" })
    .getByRole("button", { name: "Créer le brouillon" })
    .click();
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const publish = page.getByRole("dialog", { name: "Publier la v1" });
  await publish.getByRole("button", { name: "Publier la v1" }).click();
  await expect(page.locator("[data-version-status]").first()).toHaveText("Publiée");
  await page.getByRole("navigation").getByRole("link", { name: "Paramètres" }).click();

  // The Océan preset: its night blue is lightened by the API, and the panel says so.
  const charter = page.locator('section[aria-labelledby="branding"]');
  await charter.getByRole("button", { name: /Océan/ }).click();
  await expect(charter.getByText(/Couleurs ajustées/)).toBeVisible();
  await expect(charter.getByRole("listitem").first()).toContainText("#4A9FEE");
  await charter.getByRole("button", { name: "Enregistrer" }).click();
  await expect(charter.getByRole("button", { name: "Par défaut" })).toBeEnabled();

  // A synthetic PNG logo (squares, no text): next to the name once the server renders again.
  await charter.getByLabel("Ajouter un logo (PNG)").setInputFiles({
    name: "logo.png",
    mimeType: "image/png",
    buffer: LOGO,
  });
  await expect(charter.getByRole("img", { name: "Logo de l'établissement" })).toBeVisible();
  await expect(page.locator("header img")).toBeVisible();

  await page.getByRole("button", { name: "Créer le lien public" }).click();
  const url = page.locator("[data-public-url]");
  await expect(url).toContainText("/p/");
  const path = new URL((await url.textContent())!).pathname;

  // The administration, JavaScript off: the night colours are there from the first render.
  const office = await browser.newContext({
    ...devices["Desktop Chrome"],
    baseURL,
    locale: "fr-FR",
    storageState: ADMIN_STATE,
    javaScriptEnabled: false,
  });
  const screen = await office.newPage();
  await screen.goto(admin);
  await expect(screen.locator('a[href="#main"]')).toHaveCSS(
    "background-color",
    "rgb(74, 159, 238)", // primary, night: #4A9FEE
  );
  await expect(screen.locator('button[lang="fr"]')).toHaveCSS(
    "border-top-color",
    "rgb(51, 170, 207)", // secondary, night: #33AACF
  );
  await expect(screen.locator("body")).toHaveCSS("font-family", /montserrat/i);
  await expect(screen.locator("header img")).toHaveAttribute("src", /\/branding\/logo\?v=/);
  await office.close();

  // A student's phone, no account, JavaScript off: the day colours from the first render.
  const phone = await browser.newContext({
    ...devices["Pixel 7"],
    baseURL,
    locale: "fr-FR",
    storageState: { cookies: [], origins: [] },
    javaScriptEnabled: false,
  });
  const html = await (await phone.request.get(path)).text();
  expect(html).toContain("<style data-charter");
  expect(html).toContain("--z-secondary:#007492");
  const student = await phone.newPage();
  await student.goto(path);
  await expect(student.locator('button[lang="fr"][aria-pressed="true"]')).toHaveCSS(
    "border-top-color",
    "rgb(0, 116, 146)", // secondary, day: #007492
  );
  await expect(student.locator("body")).toHaveCSS("font-family", /montserrat/i);
  await phone.close();

  // Back to the default: no charter style left in the page.
  await charter.getByRole("button", { name: "Par défaut" }).click();
  await expect(charter.getByRole("button", { name: "Par défaut" })).toBeDisabled();
  const plain = await (await page.request.get(admin)).text();
  expect(plain).not.toContain("<style data-charter");
});
