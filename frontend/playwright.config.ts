import { resolve } from "node:path";

import { defineConfig, devices } from "@playwright/test";

import { ADMIN_STATE } from "./e2e/helpers/accounts";
import { backend, databaseUrl, python } from "./e2e/helpers/backend";
import { EXPORTER_CONTAINER, exporterMode, repository } from "./e2e/helpers/exporter";

/**
 * End-to-end: a dedicated API on port 8001 against its own database (never the dev data,
 * nor the API tests' database, which they wipe),
 * a Celery worker, and a production build of the frontend on port 3100 whose /api rewrite
 * points at the API. API and worker share Redis database 14: a development worker (database
 * 0) never takes an end-to-end task.
 *
 * Exports need WeasyPrint (Pango): on Windows the export worker runs in the exporter
 * container (docker compose, image rebuilt if needed), on Linux (CI) on the host.
 */
const API_PORT = 8001;
const CREATE_DB = resolve(__dirname, "e2e/helpers/create-db.py");
const WEB_PORT = 3100;
const redisUrl = process.env.E2E_REDIS_URL ?? "redis://127.0.0.1:6379/14";
const backendEnv = { DATABASE_URL: databaseUrl, REDIS_URL: redisUrl, SOLVER_NUM_WORKERS: "4" };
// Same Redis database, seen from the compose network.
const containerRedisUrl = `redis://redis:6379${new URL(redisUrl).pathname}`;
const quiet = process.platform === "win32" ? ">NUL 2>&1 &" : ">/dev/null 2>&1;";

export default defineConfig({
  testDir: "./e2e",
  globalTeardown: "./e2e/helpers/teardown.ts",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  // No retry, in CI too: a test that passes on its second try hides the flaky behaviour
  // we refuse. One failure turns CI red, and its cause gets fixed.
  retries: 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    locale: "fr-FR",
    trace: "retain-on-failure",
  },
  projects: [
    // Creates the e2e superadmin with the command line, signs in, keeps the session.
    { name: "setup", testMatch: /.*\.setup\.ts/, use: { ...devices["Desktop Chrome"] } },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], storageState: ADMIN_STATE },
      dependencies: ["setup"],
    },
  ],
  webServer: [
    {
      command: `"${python}" "${CREATE_DB}" && "${python}" -m alembic upgrade head && "${python}" -m uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: backend,
      env: backendEnv,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      // Solo pool: works on Windows and Linux alike; one solve at a time is enough here.
      command: `"${python}" -m celery -A worker.celery_app worker -Q celery,nlp --pool=solo --loglevel=info`,
      cwd: backend,
      env: backendEnv,
      wait: { stderr: /ready\./ },
      reuseExistingServer: false,
      timeout: 60_000,
    },
    exporterMode === "docker"
      ? {
          command:
            `docker rm -f ${EXPORTER_CONTAINER} ${quiet} ` +
            `docker compose run --rm -T --build --name ${EXPORTER_CONTAINER} ` +
            `-e REDIS_URL=${containerRedisUrl} exporter`,
          cwd: repository,
          wait: { stderr: /ready\./ },
          reuseExistingServer: false,
          timeout: 600_000, // first run: the image is built
        }
      : {
          command: `"${python}" -m celery -A worker.celery_app worker -Q export --pool=solo -n export@e2e --loglevel=info`,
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
