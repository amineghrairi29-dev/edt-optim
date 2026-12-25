import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

/** A new establishment holding mini.json, with one finished generation. */
async function establishmentWithTimetable(page: Page) {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E versions ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });
}

async function publish(page: Page, n: number) {
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Publier la v${n}` });
  await dialog.getByRole("button", { name: `Publier la v${n}` }).click();
  await expect(dialog).toBeHidden();
  await expect(page.locator("[data-version-status]").first()).toHaveText("Publiée");
}

test("publish, revise with a manual edit, then republish", async ({ page }) => {
  await establishmentWithTimetable(page);

  // From the run to a draft: the first term comes first.
  await page.getByRole("link", { name: "Créer une version" }).click();
  await expect(page.getByText("Aucun semestre pour l'instant.")).toBeVisible();
  await page.getByRole("button", { name: "Nouveau semestre" }).click();
  const term = page.getByRole("dialog", { name: "Nouveau semestre" });
  await term.getByLabel("Libellé").fill("2026-2027 S1");
  await term.getByRole("button", { name: "Créer le semestre" }).click();
  const draft = page.getByRole("dialog", { name: "Nouveau brouillon" });
  await draft.getByRole("button", { name: "Créer le brouillon" }).click();
  await expect(page.getByRole("heading", { name: "v1" })).toBeVisible();
  await expect(page.locator("[data-version-status]").first()).toHaveText("Brouillon");

  // First publication: everything is new.
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  await expect(page.getByText(/Première publication de ce semestre/)).toBeVisible();
  await page.keyboard.press("Escape");
  await publish(page, 1);
  await expect(page.locator("[data-edit-tile]")).toHaveCount(0);

  // Revise: a draft v2, edited by hand (a session moved to Thursday or Friday).
  await page.getByRole("button", { name: "Réviser" }).click();
  await expect(page.getByRole("heading", { name: "v2" })).toBeVisible();
  await page.locator("[data-edit-tile]").first().click();
  const edit = page.getByRole("dialog", { name: "Modifier la séance" });
  const submit = edit.getByRole("button", { name: "Valider" });
  // The first free slot the preview accepts (verify answers for each choice).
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
  await expect(edit.locator("[data-effect]")).toBeVisible();
  await edit.getByLabel("Motif (facultatif)").fill("Salle indisponible");
  await submit.click();
  await expect(edit).toBeHidden();
  await expect(page.locator('[data-edit-kind="move"]')).toHaveCount(1);
  await expect(page.getByText("1 modification").first()).toBeVisible();

  // Republish: the dialog lists the move; v1 is archived.
  await page.getByRole("button", { name: "Publier", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Publier la v2" });
  await expect(dialog.locator('[data-count="moved"]')).toContainText("1");
  await expect(dialog.getByText("La v1 sera archivée.")).toBeVisible();
  await page.keyboard.press("Escape");
  await publish(page, 2);

  await page.getByRole("link", { name: "Changements" }).click();
  await expect(page.getByRole("heading", { name: "Changements de la v2" })).toBeVisible();
  await expect(page.getByText("Par rapport à la v1")).toBeVisible();
  await expect(page.locator('[data-change~="moved"]').first()).toBeVisible();

  await page.getByRole("navigation").getByRole("link", { name: "Versions" }).click();
  const rows = page.getByRole("list", { name: "Versions" }).getByRole("listitem");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0).locator("[data-version-status]")).toHaveText("Publiée");
  await expect(rows.nth(1).locator("[data-version-status]")).toHaveText("Archivée");
});
