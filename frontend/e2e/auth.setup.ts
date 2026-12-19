import { expect, test as setup } from "@playwright/test";

import { ADMIN, ADMIN_STATE, ensureAccount, signIn } from "./helpers/accounts";

setup("the first account, made with the command line, signs in", async ({ page }) => {
  ensureAccount(ADMIN, { superadmin: true });

  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await signIn(page, ADMIN);

  await expect(page.getByRole("heading", { name: "Établissements" })).toBeVisible();
  const cookies = await page.context().cookies();
  const session = cookies.find((c) => c.name === "__Host-edt_session");
  expect(session?.httpOnly).toBe(true);
  expect(session?.secure).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  await page.context().storageState({ path: ADMIN_STATE });
});
