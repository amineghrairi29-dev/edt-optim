import { defineConfig, devices } from "@playwright/test";

import base from "./playwright.config";
import { ADMIN_STATE } from "./e2e/helpers/accounts";

/**
 * Screenshots of the documentation (docs/screenshots/), from the end-to-end test data only:
 * the same servers, database and e2e account as `npm run test:e2e`. Not part of the e2e
 * suite: `npm run screenshots`.
 */
export default defineConfig({
  ...base,
  retries: 0,
  reporter: "list",
  projects: [
    {
      name: "setup",
      testDir: "./e2e",
      testMatch: /auth\.setup\.ts/,
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "screenshots",
      testDir: "./screenshots",
      testMatch: /.*\.shots\.ts/,
      timeout: 180_000,
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
        deviceScaleFactor: 1,
        reducedMotion: "reduce",
        storageState: ADMIN_STATE,
      },
      dependencies: ["setup"],
    },
  ],
});
