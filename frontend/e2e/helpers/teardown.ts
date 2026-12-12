import { execFileSync } from "node:child_process";

import { EXPORTER_CONTAINER, exporterMode } from "./exporter";

/** Stopping `docker compose run` does not always stop its container: remove it. */
export default function teardown() {
  if (exporterMode !== "docker") return;
  try {
    execFileSync("docker", ["rm", "-f", EXPORTER_CONTAINER], { stdio: "ignore" });
  } catch {
    // already gone
  }
}
