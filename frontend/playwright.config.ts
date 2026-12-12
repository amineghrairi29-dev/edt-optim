import { existsSync } from "node:fs";
import { resolve } from "node:path";

import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end: a dedicated API on port 8001 against the test database (never the dev data),
 * a Celery worker, and a production build of the frontend on port 3100 whose /api rewrite
 * points at the API. API and worker share Redis database 14: a development worker (database
 * 0) never takes an end-to-end task.
 */
const API_PORT = 8001;
const WEB_PORT = 3100;
const backend = resolve(__dirname, "../backend");
const venvPython = resolve(
  backend,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);
const python = process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : "python");
const databaseUrl =
  process.env.E2E_DATABASE_URL ??
  process.env.DATABASE_URL_TEST ??
  "postgresql+psycopg://edt:edt@127.0.0.1:5434/edt_optim_test";
const redisUrl = process.env.E2E_REDIS_URL ?? "redis://127.0.0.1:6379/14";
const backendEnv = { DATABASE_URL: databaseUrl, REDIS_URL: redisUrl, SOLVER_NUM_WORKERS: "4" };

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    locale: "fr-FR",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${python}" -m alembic upgrade head && "${python}" -m uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: backend,
      env: backendEnv,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      // Solo pool: works on Windows and Linux alike; one solve at a time is enough here.
      command: `"${python}" -m celery -A worker.celery_app worker --pool=solo --loglevel=info`,
      cwd: backend,
      env: backendEnv,
      wait: { stderr: /ready\./ },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      // Rewrites are fixed at build time: build with API_ORIGIN pointing at the e2e API.
      command: `npx next build && npx next start -H 127.0.0.1 -p ${WEB_PORT}`,
      env: { API_ORIGIN: `http://127.0.0.1:${API_PORT}`, NEXT_TELEMETRY_DISABLED: "1" },
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
