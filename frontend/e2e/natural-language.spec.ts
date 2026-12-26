import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

/** Types a sentence, waits for the card, accepts every change and saves. */
async function readAndAccept(page: Page, sentence: string, count: number) {
  await page.getByLabel("Contrainte en une phrase").fill(sentence);
  await page.getByRole("button", { name: "Lire la phrase" }).click();
  const card = page.getByRole("region", { name: "Ce qui a été compris" });
  await expect(card).toContainText("Lu par les règles");
  const accept = card.getByRole("button", { name: /^Valider :/ });
  await expect(accept).toHaveCount(count);
  for (let i = 0; i < count; i += 1) await accept.nth(i).click();
  await card
    .getByRole("button", {
      name: count === 1 ? "Enregistrer 1 changement" : `Enregistrer ${count} changements`,
    })
    .click();
  await expect(card).toBeHidden();
}

test("a sentence read by the rules becomes saved data only once each change is validated", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E phrases ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();

  // Teachers page: the card shows the exact periods before anything is saved.
  await page.getByRole("navigation").getByRole("link", { name: "Enseignants" }).click();
  await page.getByLabel("Contrainte en une phrase").fill("Enseignant Maths absent lundi matin");
  await page.getByRole("button", { name: "Lire la phrase" }).click();
  const card = page.getByRole("region", { name: "Ce qui a été compris" });
  await expect(card).toContainText(
    "Enseignant Maths indisponible : Lundi 08:30–10:00, 10:15–11:45",
  );
  await card.getByRole("button", { name: /^Valider :/ }).click();
  await card.getByRole("button", { name: "Enregistrer 1 changement" }).click();
  await expect(card).toBeHidden();
  const row = page.getByRole("row").filter({ hasText: "Enseignant Maths" });
  // mini.json gives T1 four unavailable periods already (none on Monday).
  await expect(row).toContainText("6 indisponibles");

  // Scenario page: a closed afternoon is two closed periods, after the grid's break.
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
  const publish = page.getByRole("dialog", { name: "Publier la v1" });
  await publish.getByRole("button", { name: "Publier la v1" }).click();
  await expect(publish).toBeHidden();

  await page.getByRole("navigation").getByRole("link", { name: "Scénarios" }).click();
  await page.getByRole("button", { name: "Nouveau scénario" }).click();
  const create = page.getByRole("dialog", { name: "Nouveau scénario" });
  await create.getByLabel("Nom").fill("Vendredi après-midi libre");
  await create.getByRole("button", { name: "Créer" }).click();
  await expect(page.getByRole("heading", { name: "Vendredi après-midi libre" })).toBeVisible();

  await readAndAccept(page, "Pas de cours le vendredi après-midi", 2);
  const changes = page.getByRole("list", { name: "Changements" });
  await expect(changes.getByRole("listitem")).toHaveCount(2);
});
