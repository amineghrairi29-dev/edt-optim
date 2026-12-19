import { resolve } from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { csrfOf, ensureAccount, signIn, type Account } from "./helpers/accounts";

const MINI = resolve(__dirname, "../../data/samples/mini.json");

test.describe("signed out", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("a page asks for the login first, then comes back", async ({ page }) => {
    const account: Account = {
      email: "login@e2e.tn",
      name: "Login",
      password: "login e2e password",
    };
    ensureAccount(account);

    await page.goto("/e/00000000-0000-0000-0000-000000000000/rooms");
    await expect(page).toHaveURL(/\/login\?next=%2Fe%2F/);
    await expect(page.getByRole("heading", { name: "Connexion" })).toBeVisible();

    await signIn(page, { ...account, password: "not the password" });
    await expect(page.getByRole("main").getByRole("alert")).toHaveText(
      "E-mail ou mot de passe incorrect.",
    );

    await signIn(page, account);
    // Back where it was going: an establishment it is not a member of answers 404.
    await expect(page).toHaveURL(/\/e\/0{8}-/);

    await page.goto("/");
    await expect(page.getByText(/membre d'aucun établissement/)).toBeVisible();
    // No establishment creation for an account that is not superadmin.
    await expect(page.getByRole("button", { name: "Nouvel établissement" })).toHaveCount(0);

    await page.getByRole("button", { name: /Compte : Login/ }).click();
    await page.getByRole("menuitem", { name: "Se déconnecter" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await page.goto("/");
    await expect(page).toHaveURL(/\/login$/);
  });

  test("changing the password keeps this session and ends the others", async ({
    page,
    browser,
  }) => {
    const account: Account = {
      email: "password@e2e.tn",
      name: "Password",
      password: "first e2e password",
    };
    const changed = { ...account, password: "second e2e password" };
    ensureAccount(account);
    const elsewhere = await browser.newContext({ storageState: { cookies: [], origins: [] } });
    const other = await elsewhere.newPage();
    await other.goto("/login");
    await signIn(other, account);
    await expect(other).toHaveURL(/\/$/);

    await page.goto("/login");
    await signIn(page, account);
    await page.getByRole("button", { name: /Compte : Password/ }).click();
    await page.getByRole("menuitem", { name: "Changer mon mot de passe" }).click();
    await expect(page.getByRole("heading", { name: "Changer mon mot de passe" })).toBeVisible();
    await page.getByLabel("Mot de passe actuel").fill(account.password);
    await page.getByLabel("Nouveau mot de passe").fill(changed.password);
    await page.getByLabel("Confirmer le mot de passe").fill(changed.password);
    await page.getByRole("button", { name: "Changer le mot de passe" }).click();
    await expect(page.getByRole("main").getByRole("status")).toHaveText(/Mot de passe changé/);

    // This session goes on; the other browser's is closed.
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /tablissements/ })).toBeVisible();
    await other.reload();
    await expect(other).toHaveURL(/\/login/);

    // The old password no longer opens a session, the new one does.
    await signIn(other, account);
    await expect(other.getByRole("main").getByRole("alert")).toHaveText(
      "E-mail ou mot de passe incorrect.",
    );
    await signIn(other, changed);
    await expect(other).toHaveURL(/\/$/);
    await elsewhere.close();
  });
});

async function establishmentWithMini(page: Page): Promise<string> {
  await page.goto("/");
  await page.getByLabel("Nom de l'établissement").fill(`E2E membres ${Date.now()}`);
  await page.getByRole("button", { name: "Nouvel établissement" }).click();
  await expect(page.getByRole("heading", { name: "Paramètres" })).toBeVisible();
  await page.getByLabel("Fichier Instance (.json)").setInputFiles(MINI);
  await expect(page.getByText(/Import terminé/)).toBeVisible();
  const id = /\/e\/([^/]+)\//.exec(page.url())?.[1];
  if (!id) throw new Error(`no establishment id in ${page.url()}`);
  return id;
}

test("an admin invites a reader, who views but cannot generate", async ({ page, browser }) => {
  const establishment = await establishmentWithMini(page);
  const email = `reader-${Date.now()}@e2e.tn`;

  // The admin invites: the link is shown once, the token in the fragment.
  await page.getByRole("navigation").getByRole("link", { name: "Membres" }).click();
  await page.getByLabel("E-mail").fill(email);
  await page.getByRole("button", { name: "Créer le lien d'invitation" }).click();
  const link = await page.getByTestId("created-link").inputValue();
  expect(link).toMatch(/\/invite#[\w-]{20,}$/);
  await expect(page.getByRole("table", { name: "Invitations en attente" })).toContainText(email);

  // The reader opens it in another browser and creates the account.
  const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const reader = await context.newPage();
  await reader.goto(link);
  await expect(reader.getByText(/en tant que Lecteur/)).toBeVisible();
  // The token left the address bar.
  await expect(reader).toHaveURL(/\/invite$/);
  await reader.getByLabel("Votre nom").fill("Rim Lectrice");
  await reader.getByLabel("Mot de passe", { exact: true }).fill("reader e2e password");
  await reader.getByLabel("Confirmer le mot de passe").fill("reader e2e password");
  await reader.getByRole("button", { name: "Créer mon compte" }).click();

  // Signed in, on the establishment's timetable, as a reader.
  await expect(reader).toHaveURL(new RegExp(`/e/${establishment}$`));
  await expect(reader.getByRole("heading", { name: "Emploi du temps" })).toBeVisible();
  await expect(reader.getByRole("button", { name: "Générer" })).toHaveCount(0);
  const nav = reader.getByRole("navigation");
  await expect(nav.getByRole("link", { name: "Paramètres" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Membres" })).toHaveCount(0);
  await nav.getByRole("link", { name: "Enseignants" }).click();
  await expect(reader.getByText("Enseignant Français")).toBeVisible();
  await expect(reader.getByRole("button", { name: "Nouvel enseignant" })).toHaveCount(0);

  // The API refuses too, whatever the interface shows.
  const started = await reader.request.post(`/api/establishments/${establishment}/solves`, {
    data: { time_limit_s: 5 },
    headers: { "X-CSRF-Token": await csrfOf(reader) },
  });
  expect(started.status()).toBe(403);
  expect((await started.json()).errors[0].code).toBe("forbidden_role");
  // Without the CSRF header, refused before the role is even looked at.
  const forged = await reader.request.post(`/api/establishments/${establishment}/solves`, {
    data: { time_limit_s: 5 },
  });
  expect((await forged.json()).errors[0].code).toBe("csrf_failed");

  // The admin sees the new member; the link is used up.
  await page.reload();
  await expect(page.getByRole("row", { name: new RegExp(email) })).toContainText("Lecteur");
  const again = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const late = await again.newPage();
  await late.goto(link);
  await expect(late.getByRole("main").getByRole("alert")).toContainText("a déjà été utilisé");
  await again.close();
  await context.close();
});
