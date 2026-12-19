import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

import { expect, type Page } from "@playwright/test";

import { backend, databaseUrl, python } from "./backend";

export type Account = { email: string; name: string; password: string };

/** The e2e superadmin: creates the establishments of every scenario. */
export const ADMIN: Account = {
  email: "admin@e2e.tn",
  name: "Admin E2E",
  password: "e2e admin password",
};
export const ADMIN_STATE = resolve(__dirname, "../.auth/admin.json");

function cli(args: string[], input?: string) {
  return spawnSync(python, ["-m", "app.cli", ...args], {
    cwd: backend,
    env: { ...process.env, DATABASE_URL: databaseUrl },
    input: input === undefined ? undefined : `${input}\n`,
    encoding: "utf-8",
  });
}

/**
 * The account exists with this password (created, or reset if an earlier run made it), as
 * the first account of a real installation is: with the command line.
 */
export function ensureAccount(account: Account, { superadmin = false } = {}) {
  const created = cli(
    [
      "create-user",
      "--email",
      account.email,
      "--name",
      account.name,
      "--password-stdin",
      ...(superadmin ? ["--superadmin"] : []),
    ],
    account.password,
  );
  if (created.status === 0) return;
  if (!created.stderr.includes("already uses")) throw new Error(created.stderr);
  const reset = cli(
    ["reset-password", "--email", account.email, "--password-stdin"],
    account.password,
  );
  if (reset.status !== 0) throw new Error(reset.stderr);
  const role = cli([
    "set-superadmin",
    "--email",
    account.email,
    ...(superadmin ? [] : ["--revoke"]),
  ]);
  if (role.status !== 0) throw new Error(role.stderr);
}

export async function signIn(page: Page, account: Account) {
  await page.getByLabel("Adresse e-mail").fill(account.email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(account.password);
  await page.getByRole("button", { name: "Se connecter" }).click();
}

/** The CSRF token of the page's session (the cookie the interface echoes). */
export async function csrfOf(page: Page) {
  const cookies = await page.context().cookies();
  const token = cookies.find((c) => c.name.endsWith("edt_csrf"))?.value;
  expect(token).toBeTruthy();
  return token!;
}
