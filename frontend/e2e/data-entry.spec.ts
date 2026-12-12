import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

test("import mini.json, add a teacher, validate, then follow an error to its row", async ({
  page,
}) => {
  // A new establishment: the test never depends on data left by another run.
  await page.goto("/");
  const name = `E2E ${Date.now()}`;
  await page.getByLabel("Nom de l'établissement").fill(name);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();

  // Settings: import the sample Instance.
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await expect(page.getByRole("banner")).toContainText(name);
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();

  // Teachers: the imported rows, then a new teacher with one unavailable slot.
  await page.getByRole("navigation").getByRole("link", { name: "Enseignants" }).click();
  await expect(page.getByRole("heading", { name: "Enseignants" })).toBeVisible();
  await expect(page.getByRole("row", { name: /T1/ })).toBeVisible();
  await page.getByRole("button", { name: "Nouvel enseignant" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Identifiant").fill("T99");
  await dialog.getByLabel("Nom").fill("Enseignant E2E");
  await dialog.getByRole("button", { name: /Lundi, 08:30–10:00/ }).click();
  await expect(
    dialog.getByRole("button", { name: /Lundi, 08:30–10:00 : indisponible/ }),
  ).toBeVisible();
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(dialog).toBeHidden();
  const row = page.getByRole("row", { name: /Enseignant E2E/ });
  await expect(row).toContainText("1 indisponible");

  // Same id again: the API's 409 shows on the id field.
  await page.getByRole("button", { name: "Nouvel enseignant" }).click();
  await dialog.getByLabel("Identifiant").fill("T99");
  await dialog.getByLabel("Nom").fill("Doublon");
  await dialog.getByRole("button", { name: "Créer" }).click();
  await expect(dialog.getByLabel("Identifiant")).toHaveAttribute("aria-invalid", "true");
  await expect(dialog.getByText("Cet identifiant existe déjà.")).toBeVisible();
  await dialog.getByRole("button", { name: "Annuler" }).click();

  // Validate: everything is consistent.
  await page.getByRole("button", { name: "Vérifier" }).click();
  const panel = page.getByRole("dialog");
  await expect(panel.getByText(/Aucun problème/)).toBeVisible();
  await page.keyboard.press("Escape");

  // Remove Friday from the grid: T1's Friday slots fall outside it.
  await page.getByRole("navigation").getByRole("link", { name: "Paramètres" }).click();
  await page.getByRole("checkbox", { name: "Vendredi" }).click();
  await page
    .getByRole("form", { name: "Grille horaire" })
    .getByRole("button", { name: "Enregistrer" })
    .click();
  await expect(page.getByText("Enregistré").first()).toBeVisible();

  await page.getByRole("button", { name: "Vérifier" }).click();
  const error = panel.getByRole("link", { name: /Enseignant T1/ });
  await expect(error).toContainText("en dehors de la grille");
  await error.click();

  await expect(page).toHaveURL(/\/teachers\?highlight=T1$/);
  const t1 = page.locator('tr[data-row-id="T1"]');
  await expect(t1).toHaveAttribute("data-highlighted", "true");
  await expect(t1).toHaveAttribute("data-invalid", "true");
  await expect(t1).toBeFocused();
});
