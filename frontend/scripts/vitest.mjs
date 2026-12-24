// Starts Vitest from the real path of the project.
// On Windows a terminal can open in "c:\..." (lower-case drive): the CLI is then loaded from
// "c:/.../node_modules/vitest" while Vite resolves `import "vitest"` in the tests to "C:/...".
// Node keeps both copies, the tests register on a runner that is not running, and every file
// fails with "Vitest failed to find the current suite".
import { realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

process.chdir(realpathSync.native(process.cwd()));
await import(pathToFileURL(realpathSync.native("node_modules/vitest/vitest.mjs")).href);
