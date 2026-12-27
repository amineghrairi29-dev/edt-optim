import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

import {
  expect,
  test,
  type Browser,
  type BrowserContext,
  type Locator,
  type Page,
} from "@playwright/test";

import { python } from "../e2e/helpers/backend";
import { repository } from "../e2e/helpers/exporter";
import { tilesPng } from "../e2e/helpers/png";
import ar from "../messages/ar.json";
import fr from "../messages/fr.json";

/**
 * Screenshots for the documentation, in French and Arabic, from the end-to-end sample
 * (mini-nested.json) and, for the README, s.json: synthetic names only. Stable names; compressed by compress.py.
 *   c1-*: versions, publication, changes (desktop)
 *   c2-*: the public page of a group (phone), its holiday state, the public access panel
 *   c4-*: the charter panel, then the Océan preset with a synthetic logo (no text), on an
 *         admin screen and on the public page
 *   c5-*: group names at the Excel import (synthetic workbook, fill-groups.py): the
 *         proposals with a conflict, then the remembered decisions in the settings
 *   d1-*: phase D, item 1: a scenario compared with its control, a scenario without
 *         timetable and its diagnosis, the term's dashboard, the publication of a
 *         scenario's draft blocked until confirmed
 *   d2-*: phase D, item 2: a sentence read by the rules on the teachers page (Latin
 *         darija, every change still to decide) and on a scenario, the setting that
 *         allows an online model
 *   readme-*: the head of the README: a fuller timetable (s.json, synthetic names), Zellige,
 *             and the GIF of its generation (frames assembled by gif.py)
 */
const NESTED = resolve(__dirname, "../../data/samples/mini-nested.json");
const SMALL = resolve(__dirname, "../../data/samples/s.json");
const OUT = resolve(repository, "docs/screenshots");
const COMPRESS = resolve(__dirname, "compress.py");
const GIF = resolve(__dirname, "gif.py");
const FILL_GROUPS = resolve(__dirname, "../e2e/helpers/fill-groups.py");
const LOCALES = { fr, ar } as const;
type Locale = keyof typeof LOCALES;
type Messages = typeof fr;

/** A message of the interface, its {arguments} replaced. */
function text(locale: Locale, pick: (m: Messages) => string, args: Record<string, string> = {}) {
  return Object.entries(args).reduce(
    (s, [k, v]) => s.replaceAll(`{${k}}`, v),
    pick(LOCALES[locale] as Messages),
  );
}

/** ISO date of a day shifted from the Monday of this week, in Tunis (UTC+1) like the API. */
function fromMonday(days: number): string {
  const day = new Date(Date.now() + 3_600_000);
  day.setUTCHours(12, 0, 0, 0);
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7) + days);
  return day.toISOString().slice(0, 10);
}

async function setLocale(context: BrowserContext, locale: Locale, baseURL: string) {
  await context.addCookies([{ name: "NEXT_LOCALE", value: locale, url: baseURL }]);
}

async function shoot(target: Page | Locator, name: string) {
  await target.screenshot({ path: resolve(OUT, `${name}.png`), animations: "disabled" });
}

async function settle(page: Page) {
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => document.fonts.ready);
}

async function phone(browser: Browser, locale: Locale, baseURL: string) {
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    reducedMotion: "reduce",
    baseURL,
    locale: "fr-FR",
    storageState: { cookies: [], origins: [] },
  });
  await setLocale(context, locale, baseURL);
  return context;
}

test.beforeAll(() => mkdirSync(OUT, { recursive: true }));
test.afterAll(() => {
  execFileSync(python, [COMPRESS, OUT], { stdio: "inherit" });
});

test("phase C screenshots", async ({ page, context, browser, baseURL }) => {
  const base = baseURL!;
  await setLocale(context, "fr", base);

  // A timetable of the sample, a term with last week off, a first publication.
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill("Centre de démonstration");
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  const settingsUrl = page.url();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(NESTED);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  const timetableUrl = page.url();

  await page.getByRole("link", { name: "Créer une version" }).click();
  await page.getByRole("button", { name: "Nouveau semestre" }).click();
  const term = page.getByRole("dialog", { name: "Nouveau semestre" });
  await term.getByLabel("Libellé").fill("2026-2027 S1");
  await term.getByLabel("Début (facultatif)").fill(fromMonday(-14));
  await term.getByLabel("Fin (facultative)").fill(fromMonday(20 * 7 + 4));
  await term.locator('input[type="date"]').nth(2).fill(fromMonday(-7));
  await term.getByRole("button", { name: "Ajouter" }).click();
  await term.getByRole("button", { name: "Créer le semestre" }).click();
  await page
    .getByRole("dialog", { name: "Nouveau brouillon" })
    .getByRole("button", { name: "Créer le brouillon" })
    .click();
  await expect(page.getByRole("heading", { name: "v1" })).toBeVisible();
  await publishVersion(page, "fr", 1);

  // A revision: one session moved by hand, then the publish dialog in both languages.
  await page.getByRole("button", { name: "Réviser" }).click();
  await expect(page.getByRole("heading", { name: "v2" })).toBeVisible();
  const draftUrl = page.url();
  await moveOneSession(page);
  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(draftUrl);
    await page
      .getByRole("button", { name: text(locale, (m) => m.versions.detail.publish), exact: true })
      .click();
    const dialog = page.getByRole("dialog", {
      name: text(locale, (m) => m.versions.publish.title, { n: "2" }),
    });
    await expect(dialog.locator('[data-count="moved"]')).toBeVisible();
    await settle(page);
    await shoot(page, `c1-publish-dialog-${locale}`);
  }
  await setLocale(context, "fr", base);
  await page.goto(draftUrl);
  await publishVersion(page, "fr", 2);
  await page.getByRole("link", { name: "Changements" }).click();
  await expect(page.locator('[data-change~="moved"]').first()).toBeVisible();
  const changesUrl = page.url();
  await page.getByRole("navigation").getByRole("link", { name: "Versions" }).click();
  await page.waitForURL(/\/versions$/);
  await expect(page.locator("[data-version-status]").first()).toBeVisible();
  const versionsUrl = page.url();

  // The public link, its QR code per group.
  await page.goto(settingsUrl);
  await page.getByRole("button", { name: "Créer le lien public" }).click();
  const link = page.locator("[data-public-url]");
  await expect(link).toContainText("/p/");
  const publicPath = new URL((await link.textContent())!).pathname;

  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(versionsUrl);
    await expect(page.locator("[data-version-status]").nth(1)).toBeVisible();
    await settle(page);
    await shoot(page, `c1-versions-${locale}`);

    await page.goto(changesUrl);
    await expect(page.locator('[data-change~="moved"]').first()).toBeVisible();
    await settle(page);
    await shoot(page, `c1-changes-${locale}`);

    await page.goto(settingsUrl);
    const panel = page.locator('section[aria-labelledby="public-link"]');
    await panel.scrollIntoViewIfNeeded();
    const qr = panel.locator("img");
    await expect(qr).toBeVisible();
    await expect
      .poll(() => qr.evaluate((img: HTMLImageElement) => img.naturalWidth))
      .toBeGreaterThan(0);
    await settle(page);
    // A fixed link in the picture: the token changes on every run and stays out of the docs.
    await panel
      .locator("[data-public-url]")
      .evaluate((el) => (el.textContent = "https://edt.example.tn/p/jeton"));
    await shoot(panel, `c2-settings-public-access-${locale}`);
  }

  // A student's phone: group 1, the whole group; this week, then what changed.
  for (const locale of ["fr", "ar"] as const) {
    const context = await phone(browser, locale, base);
    const student = await context.newPage();
    await student.goto(publicPath);
    await student.getByRole("button", { name: "Groupe 1" }).click();
    await student.getByRole("button", { name: text(locale, (m) => m.public.wholeGroup) }).click();
    await expect(student.locator("[data-session]").first()).toBeVisible();
    await settle(student);
    await shoot(student, `c2-public-${locale}`);

    const changes = student.locator("[data-changes]");
    await changes.evaluate((details: HTMLDetailsElement) => (details.open = true));
    await changes.scrollIntoViewIfNeeded();
    await settle(student);
    await shoot(changes, `c2-public-changes-${locale}`);
    await context.close();
  }

  // The charter: Océan and a synthetic logo, on the admin screens and the public page.
  await setLocale(context, "fr", base);
  await page.goto(settingsUrl);
  const charter = page.locator('section[aria-labelledby="branding"]');
  await charter.getByRole("button", { name: /Océan/ }).click();
  await expect(charter.getByText(/Couleurs ajustées/)).toBeVisible();
  await charter.getByRole("button", { name: "Enregistrer" }).click();
  await expect(charter.getByRole("button", { name: "Par défaut" })).toBeEnabled();
  await charter.getByLabel("Ajouter un logo (PNG)").setInputFiles({
    name: "logo.png",
    mimeType: "image/png",
    buffer: tilesPng([
      [0, 105, 180],
      [51, 170, 207],
      [240, 144, 40],
    ]),
  });
  await expect(charter.getByRole("img")).toBeVisible();

  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(settingsUrl);
    const panel = page.locator('section[aria-labelledby="branding"]');
    await panel.scrollIntoViewIfNeeded();
    await expect(panel.locator("[data-theme-sample]").first()).toBeVisible();
    await expect(panel.getByRole("img")).toBeVisible();
    await settle(page);
    await shoot(panel, `c4-settings-charter-${locale}`);

    await page.goto(timetableUrl);
    await expect(page.getByText(text(locale, (m) => m.timetable.badges.verified))).toBeVisible();
    await expect(page.locator("header img")).toBeVisible();
    await settle(page);
    await shoot(page, `c4-admin-ocean-${locale}`);

    const mobile = await phone(browser, locale, base);
    const student = await mobile.newPage();
    await student.goto(publicPath);
    await student.getByRole("button", { name: "Groupe 1" }).click();
    await student.getByRole("button", { name: text(locale, (m) => m.public.wholeGroup) }).click();
    await expect(student.locator("[data-session]").first()).toBeVisible();
    await settle(student);
    await shoot(student, `c4-public-ocean-${locale}`);
    await mobile.close();
  }

  // Back to the default charter: the holiday pictures stay those of phase C, item 2.
  await setLocale(context, "fr", base);
  await page.goto(settingsUrl);
  await charter.getByRole("button", { name: "Retirer le logo" }).click();
  await charter.getByRole("button", { name: "Par défaut" }).click();
  await expect(charter.getByRole("button", { name: "Par défaut" })).toBeDisabled();

  // This week becomes a holiday: the page says so and shows the week classes resume.
  await setLocale(context, "fr", base);
  await page.goto(versionsUrl);
  await page.getByRole("button", { name: "Modifier le semestre" }).click();
  const edit = page.getByRole("dialog", { name: /Modifier « 2026-2027 S1 »/ });
  await edit.locator('input[type="date"]').nth(2).fill(fromMonday(0));
  await edit.getByRole("button", { name: "Ajouter" }).click();
  await edit.getByRole("button", { name: "Enregistrer" }).click();
  await expect(edit).toBeHidden();

  for (const locale of ["fr", "ar"] as const) {
    const context = await phone(browser, locale, base);
    const student = await context.newPage();
    await student.goto(publicPath);
    await student.getByRole("button", { name: "Groupe 1" }).click();
    await student.getByRole("button", { name: text(locale, (m) => m.public.wholeGroup) }).click();
    await expect(student.locator('[data-phase="holiday"]')).toBeVisible();
    await settle(student);
    await shoot(student, `c2-public-holiday-${locale}`);
    await context.close();
  }
});

test("phase C item 5 screenshots", async ({ page, context, baseURL }, testInfo) => {
  const base = baseURL!;
  await setLocale(context, "fr", base);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill("Centre des noms de groupes");
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  const settingsUrl = page.url();
  const template = testInfo.outputPath("modele.xlsx");
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "Télécharger le modèle" }).click(),
  ]);
  await download.saveAs(template);
  const workbook = testInfo.outputPath("groupes.xlsx");
  execFileSync(python, [FILL_GROUPS, template, workbook]);

  // The proposals, nothing decided yet: a sure spelling and a conflict on the section.
  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(settingsUrl);
    await page.getByLabel(text(locale, (m) => m.excel.file)).setInputFiles(workbook);
    const step = page.getByRole("region", { name: text(locale, (m) => m.excel.naming.title) });
    await expect(step.getByRole("radio").first()).toBeVisible();
    await step.scrollIntoViewIfNeeded();
    await settle(page);
    await shoot(step, `c5-import-group-names-${locale}`);
  }

  // Decided in French: the spelling confirmed, the section of the shared lectures chosen.
  await setLocale(context, "fr", base);
  await page.goto(settingsUrl);
  await page.getByLabel("Fichier Excel (.xlsx)").setInputFiles(workbook);
  const step = page.getByRole("region", { name: "Noms des groupes" });
  await page.getByRole("button", { name: "Confirmer la proposition sûre" }).click();
  await step.getByRole("radio", { name: /partagent 1 cours/ }).check();
  await step.getByLabel("Nom de la section").fill("Tronc commun Finance");
  await page.getByRole("button", { name: "Appliquer les choix" }).click();
  await expect(page.getByText("Aucune erreur : le fichier peut être importé.")).toBeVisible();
  await page.getByRole("button", { name: "Importer" }).click();
  await expect(page.getByText(/Import terminé/)).toBeVisible();

  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(settingsUrl);
    const title = text(locale, (m) => m.settings.groupAliases.title);
    const panel = page.getByRole("region", { name: title });
    await expect(panel.getByRole("row")).toHaveCount(3);
    await panel.scrollIntoViewIfNeeded();
    await settle(page);
    await shoot(panel, `c5-settings-group-aliases-${locale}`);
  }
});

test("phase D item 1 screenshots", async ({ page, context, baseURL }) => {
  const base = baseURL!;
  await setLocale(context, "fr", base);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill("Centre des scénarios");
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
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
  await expect(page.getByRole("heading", { name: "v1" })).toBeVisible();
  await publishVersion(page, "fr", 1);

  // A scenario with a room added and a teacher off on Monday, solved with its control.
  await page.getByRole("navigation").getByRole("link", { name: "Scénarios" }).click();
  await newScenario(page, "Salle de la mairie, Maths sans lundi");
  const form = page.getByRole("form", { name: "Ajouter un changement" });
  await chooseOption(page, form.getByRole("combobox", { name: "Changement" }), "Ajouter une salle");
  await form.getByLabel("Identifiant").fill("R9");
  await form.getByLabel("Nom", { exact: true }).fill("Salle de la mairie");
  await form.getByLabel("Places").fill("40");
  await form.getByRole("button", { name: "Ajouter" }).click();
  await expect(page.getByRole("list", { name: "Changements" }).getByRole("listitem")).toHaveCount(
    1,
  );
  await chooseOption(
    page,
    form.getByRole("combobox", { name: "Changement" }),
    "Enseignant indisponible",
  );
  await chooseOption(page, form.getByRole("combobox", { name: "Enseignant" }), "Enseignant Maths");
  await chooseOption(page, form.getByRole("combobox", { name: "Jour" }), "Lundi");
  await form.getByRole("button", { name: "Ajouter" }).click();
  await expect(page.getByRole("list", { name: "Changements" }).getByRole("listitem")).toHaveCount(
    2,
  );
  await solveScenario(page);
  await expect(page.getByRole("table", { name: "Comparaison avec le témoin" })).toBeVisible({
    timeout: 120_000,
  });
  const comparedUrl = page.url();

  // A scenario without timetable: four days closed, the two-session lecture has one.
  await newScenario(page, "Semaine d'un seul jour");
  for (const day of ["Lundi", "Mardi", "Mercredi", "Jeudi"]) {
    await chooseOption(
      page,
      form.getByRole("combobox", { name: "Changement" }),
      "Fermer un créneau",
    );
    await chooseOption(page, form.getByRole("combobox", { name: "Jour" }), day);
    await form.getByRole("button", { name: "Ajouter" }).click();
  }
  await expect(page.getByRole("list", { name: "Changements" }).getByRole("listitem")).toHaveCount(
    4,
  );
  await solveScenario(page);
  await expect(page.locator("[data-diagnosis]")).toBeVisible({ timeout: 120_000 });
  const diagnosisUrl = page.url();

  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(comparedUrl);
    const comparison = text(locale, (m) => m.scenarios.comparison.title);
    await expect(page.getByRole("table", { name: comparison })).toBeVisible();
    await settle(page);
    await shoot(page, `d1-scenario-comparison-${locale}`);

    await page.goto(diagnosisUrl);
    await expect(page.locator("[data-diagnosis]")).toBeVisible();
    await settle(page);
    await shoot(page.locator("article"), `d1-scenario-diagnosis-${locale}`);

    await page.goto(comparedUrl.replace(/\/scenarios.*/, "/dashboard"));
    await expect(page.locator("[data-scenario]")).toHaveCount(2);
    await settle(page);
    await shoot(page, `d1-dashboard-${locale}`);
  }

  // The draft of the first scenario depends on a room the data does not have.
  await setLocale(context, "fr", base);
  await page.goto(comparedUrl);
  await page.getByRole("button", { name: "Créer un brouillon" }).click();
  await expect(page.getByRole("heading", { name: "v2" })).toBeVisible();
  const draftUrl = page.url();
  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(draftUrl);
    await page
      .getByRole("button", { name: text(locale, (m) => m.versions.detail.publish), exact: true })
      .click();
    const confirm = text(locale, (m) => m.versions.publish.confirm, { n: "2" });
    const dialog = page.getByRole("dialog", { name: confirm });
    await dialog.getByRole("button", { name: confirm }).click();
    await expect(dialog.locator("[data-scenario-pending]")).toBeVisible();
    // The dialog scrolls: show its end, the list with the confirmation and the held button.
    const held = text(locale, (m) => m.versions.publish.pending.button, { n: "2" });
    await dialog.getByRole("button", { name: held }).scrollIntoViewIfNeeded();
    await settle(page);
    await shoot(page, `d1-publish-pending-${locale}`);
  }
});

test("phase D item 2 screenshots", async ({ page, context, baseURL }) => {
  const base = baseURL!;
  await setLocale(context, "fr", base);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill("Centre des phrases");
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  const settingsUrl = page.url();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(NESTED);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Enseignants" }).click();
  await expect(page.getByRole("heading", { name: "Enseignants" })).toBeVisible();
  const teachersUrl = page.url();

  // The card of a Latin darija sentence: exact periods, nothing saved until decided.
  for (const locale of ["fr", "ar"] as const) {
    await setLocale(context, locale, base);
    await page.goto(teachersUrl);
    const input = page.getByRole("region", { name: text(locale, (m) => m.nlp.title) });
    await input
      .getByLabel(text(locale, (m) => m.nlp.label))
      .fill("Enseignant Maths ma yjich nhar el thnin ba3d 13h");
    await input.getByRole("button", { name: text(locale, (m) => m.nlp.read) }).click();
    await expect(
      input.getByRole("region", { name: text(locale, (m) => m.nlp.understood) }),
    ).toBeVisible();
    await settle(page);
    await shoot(input, `d2-sentence-teacher-${locale}`);
  }

  // A scenario: a closed afternoon is two periods, after the grid's break.
  await setLocale(context, "fr", base);
  await page.goto(teachersUrl);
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
  await expect(page.getByRole("heading", { name: "v1" })).toBeVisible();
  await publishVersion(page, "fr", 1);
  await page.getByRole("navigation").getByRole("link", { name: "Scénarios" }).click();
  await newScenario(page, "Vendredi après-midi libre");
  const input = page.getByRole("region", { name: "Écrire une contrainte" });
  await input.getByLabel("Contrainte en une phrase").fill("Pas de cours le vendredi après-midi");
  await input.getByRole("button", { name: "Lire la phrase" }).click();
  const card = input.getByRole("region", { name: "Ce qui a été compris" });
  await card
    .getByRole("button", { name: /^Valider :/ })
    .first()
    .click();
  // The "v1 publiée" toast would cover the card.
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(0, { timeout: 10_000 });
  await settle(page);
  await shoot(input, "d2-sentence-scenario-fr");

  // The setting: off by default, disabled while no online model is configured.
  await page.goto(settingsUrl);
  const panel = page.getByRole("region", { name: "Contraintes en langage naturel" });
  await panel.scrollIntoViewIfNeeded();
  await settle(page);
  await shoot(panel, "d2-settings-fr");
});

async function newScenario(page: Page, name: string) {
  await page.getByRole("button", { name: "Nouveau scénario" }).click();
  const dialog = page.getByRole("dialog", { name: "Nouveau scénario" });
  await dialog.getByLabel("Nom").fill(name);
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
}

async function chooseOption(page: Page, combobox: Locator, option: string | RegExp) {
  await combobox.click();
  await page.getByRole("option", { name: option }).click();
}

async function solveScenario(page: Page) {
  await chooseOption(page, page.getByRole("combobox", { name: "Durée" }), "30 s");
  await page.getByRole("button", { name: "Calculer" }).click();
}

async function publishVersion(page: Page, locale: Locale, n: number) {
  await page
    .getByRole("button", { name: text(locale, (m) => m.versions.detail.publish), exact: true })
    .click();
  const confirm = text(locale, (m) => m.versions.publish.confirm, { n: String(n) });
  const dialog = page.getByRole("dialog", { name: confirm });
  await dialog.getByRole("button", { name: confirm }).click();
  await expect(dialog).toBeHidden();
}

/** The first session moved to the first free slot the server accepts (as in versions.spec). */
async function moveOneSession(page: Page) {
  await page.locator("[data-edit-tile]").first().click();
  const edit = page.getByRole("dialog", { name: "Modifier la séance" });
  const submit = edit.getByRole("button", { name: "Valider" });
  const verdict = edit.locator("[data-effect], [role=alert]");
  search: for (const day of ["Jeudi", "Vendredi", "Mercredi", "Mardi"]) {
    await edit.getByRole("combobox", { name: "Jour" }).click();
    await page.getByRole("option", { name: day }).click();
    for (const start of ["08:30", "10:15", "13:00", "14:45"]) {
      await edit.getByRole("combobox", { name: "Début" }).click();
      await page.getByRole("option", { name: new RegExp(`^${start}`) }).click();
      await expect(verdict).toBeVisible();
      await expect(edit.getByText("Vérification…")).toBeHidden();
      if (await submit.isEnabled()) break search;
    }
  }
  await edit.getByLabel("Motif (facultatif)").fill("Salle indisponible");
  await submit.click();
  await expect(edit).toBeHidden();
}

test("README screenshot", async ({ page, context, baseURL }) => {
  await setLocale(context, "fr", baseURL!);
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill("Centre de démonstration");
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(SMALL);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
  await expect(page.locator("[data-tile]").first()).toBeVisible();
  await settle(page);
  await shoot(page, "readme-timetable-fr");
});

test.describe("README GIF", () => {
  // The tiles' entrance is what the GIF shows: motion on, for this test only.
  test.use({ reducedMotion: "no-preference" });

  test("README GIF", async ({ page, context, baseURL }, testInfo) => {
    await setLocale(context, "fr", baseURL!);
    await page.goto("/");
    await page.getByLabel("Nom de l'établissement").fill("Centre de démonstration");
    await page.getByRole("button", { name: "Nouvel établissement" }).click();
    await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
    await page.getByLabel("Fichier Instance (.json)").setInputFiles(SMALL);
    await expect(page.getByText(/Import terminé/)).toBeVisible();
    await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
    await page.getByText("Rapide").click();
    await settle(page);
    await expect(page.getByText(/Import terminé/)).toBeHidden({ timeout: 20_000 });

    // Frames as fast as the browser gives them, from the empty grid until 2.5 s after the
    // verified badge; gif.py keeps one every 150 ms.
    const frames = testInfo.outputPath("frames");
    mkdirSync(frames, { recursive: true });
    const start = Date.now();
    const times: number[] = [];
    const frame = async () => {
      times.push(Date.now() - start);
      const name = `f${String(times.length).padStart(4, "0")}.png`;
      await page.screenshot({ path: resolve(frames, name) });
    };
    for (let i = 0; i < 4; i++) await frame();
    await page.getByRole("button", { name: "Générer" }).click();
    const verified = page.getByText("0 conflit, vérifié");
    let end = Date.now() + 30_000;
    while (Date.now() < end) {
      await frame();
      if (end - Date.now() > 2500 && (await verified.isVisible())) end = Date.now() + 2500;
    }
    await expect(verified).toBeVisible();
    writeFileSync(resolve(frames, "times.json"), JSON.stringify(times));
    execFileSync(python, [GIF, frames, resolve(OUT, "readme-generation-fr.gif")], {
      stdio: "inherit",
    });
  });
});
