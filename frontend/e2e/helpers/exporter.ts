import { resolve } from "node:path";

/** Where the export worker of the end-to-end tests runs (see playwright.config.ts). */
export const exporterMode: "docker" | "host" =
  process.env.E2E_EXPORTER === "host" || process.env.E2E_EXPORTER === "docker"
    ? process.env.E2E_EXPORTER
    : process.platform === "win32"
      ? "docker"
      : "host";

export const EXPORTER_CONTAINER = "edt-optim-e2e-exporter";
export const repository = resolve(__dirname, "../../..");
