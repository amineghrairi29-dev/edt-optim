import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

/** A new establishment holding mini.json, with a term and its published v1. */
async function publishedTimetable(page: Page) {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E scénarios ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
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
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Publier la v1" });
  await dialog.getByRole("button", { name: "Publier la v1" }).click();
  await expect(dialog).toBeHidden();
}

test("a scenario is compared with its control; its draft is published only once confirmed", async ({
  page,
}) => {
  await publishedTimetable(page);

  // A scenario copies the published v1 and adds a room absent from the data.
  await page.getByRole("navigation").getByRole("link", { name: "Scénarios" }).click();
  await page.getByRole("button", { name: "Nouveau scénario" }).click();
  const create = page.getByRole("dialog", { name: "Nouveau scénario" });
  await create.getByLabel("Nom").fill("Avec la salle de la mairie");
  await expect(create.getByRole("combobox", { name: "Version copiée" })).toHaveText("v1 (publiée)");
  await create.getByRole("button", { name: "Créer" }).click();
  await expect(page.getByRole("heading", { name: "Avec la salle de la mairie" })).toBeVisible();
  await expect(page.getByText("Copie figée de la v1")).toBeVisible();

  const form = page.getByRole("form", { name: "Ajouter un changement" });
  await form.getByRole("combobox", { name: "Changement" }).click();
  await page.getByRole("option", { name: "Ajouter une salle" }).click();
  await form.getByLabel("Identifiant").fill("R9");
  await form.getByLabel("Nom", { exact: true }).fill("Salle 9");
  await form.getByLabel("Places").fill("40");
  await form.getByLabel("Nom du changement (facultatif)").fill("Salle de la mairie");
  await form.getByRole("button", { name: "Ajouter" }).click();
  const changes = page.getByRole("list", { name: "Changements" });
  await expect(changes.getByRole("listitem")).toHaveText(["Salle de la mairie"]);

  // Solved with its control (same base, same duration), then compared.
  await page.getByRole("combobox", { name: "Durée" }).click();
  await page.getByRole("option").first().click();
  await page.getByRole("button", { name: "Calculer" }).click();
  const table = page.getByRole("table", { name: "Comparaison avec le témoin" });
  await expect(table).toBeVisible({ timeout: 120_000 });
  await expect(
    table.getByRole("columnheader", { name: "Version publiée v1 (info)" }),
  ).toBeVisible();
  await expect(table.locator("[data-indicator]")).toHaveCount(8);
  await expect(page.getByText(/Sous 3\s% d'écart/)).toBeVisible();

  // The dashboard sums it up.
  await page.getByRole("navigation").getByRole("link", { name: "Tableau de bord" }).click();
  await expect(page.locator('[data-scenario="Avec la salle de la mairie"]')).toContainText(
    "que le témoin",
  );
  await expect(page.getByRole("grid", { name: "Occupation des salles" })).toBeVisible();
  await page.goBack();

  // Its draft depends on a room the data does not have: publication is blocked.
  await page.getByRole("button", { name: "Créer un brouillon" }).click();
  await expect(page.getByRole("heading", { name: "v2" })).toBeVisible();
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Publier la v2" });
  await expect(dialog.getByText(/Cette version vient d'un scénario/)).toBeVisible();
  await dialog.getByRole("button", { name: "Publier la v2" }).click();
  const pending = dialog.locator("[data-scenario-pending]");
  await expect(pending).toContainText("Cette version dépend de changements absents des données");
  await expect(pending.getByRole("listitem")).toHaveText(["Salle de la mairie"]);
  const anyway = dialog.getByRole("button", { name: "Publier quand même la v2" });
  await expect(anyway).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(page.locator("[data-version-status]").first()).toHaveText("Brouillon");

  // Confirmed explicitly: published.
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  await dialog.getByRole("button", { name: "Publier la v2" }).click();
  await dialog.getByRole("checkbox", { name: /Je confirme publier/ }).check();
  await dialog.getByRole("button", { name: "Publier quand même la v2" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator("[data-version-status]").first()).toHaveText("Publiée");
});
