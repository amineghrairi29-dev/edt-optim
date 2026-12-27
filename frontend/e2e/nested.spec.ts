import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

const NESTED = resolve(__dirname, "../../data/samples/mini-nested.json");

// Widths are measured: without the entrance flip (rotateX under a perspective), a tile
// caught mid-animation looks wider than its lane. The layout is the same either way.
test.use({ reducedMotion: "reduce" });

test("a section lecture and a split group: subgroups side by side in the group view", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E sections ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(NESTED);
  await expect(
    page.getByText(
      /Import terminé : 4 enseignants, 4 salles, 1 section, 2 groupes, 2 sous-groupes/,
    ),
  ).toBeVisible();

  // The new entities have their pages.
  await page.getByRole("navigation").getByRole("link", { name: "Sous-groupes" }).click();
  await expect(page.getByRole("row", { name: /G1 A/ })).toBeVisible();

  // A small instance: the usual durations, no "maximum quality".
  await page.getByRole("navigation").getByRole("link", { name: "Emploi du temps" }).click();
  await expect(page.getByText("Approfondi")).toBeVisible();
  await expect(page.getByText("Qualité maximale")).toHaveCount(0);
  await page.getByText("Rapide").click();
  await page.getByRole("button", { name: "Générer" }).click();
  await expect(page.getByText("0 conflit, vérifié")).toBeVisible({ timeout: 60_000 });

  // Group 1: the section lecture twice, its TD, and one session for each subgroup.
  const g1 = page.getByRole("group", { name: "Emploi du temps : Groupe 1" });
  await expect(g1.getByRole("article")).toHaveCount(5);
  const lecture = g1.getByRole("article", { name: /Gestion, C, 1re année/ }).first();
  const tp = g1.getByRole("article", { name: /Informatique, TP, G1 A/ });
  const td = g1.getByRole("article", { name: /Anglais, TD, G1 B/ });
  await expect(tp).toBeVisible();
  await expect(td).toBeVisible();

  // A subgroup's session takes its own lane: half the width of the lecture.
  const full = (await lecture.boundingBox())!.width;
  for (const tile of [tp, td]) {
    const width = (await tile.boundingBox())!.width;
    expect(width).toBeLessThan(full * 0.6);
  }
});
