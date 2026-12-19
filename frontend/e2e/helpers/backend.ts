import { existsSync } from "node:fs";
import { resolve } from "node:path";

/** The backend folder and its Python (the venv when there is one), for config and tests. */
export const backend = resolve(__dirname, "../../../backend");
const venvPython = resolve(
  backend,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);
export const python = process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : "python");

/** The end-to-end database (never the development data). */
export const databaseUrl =
  process.env.E2E_DATABASE_URL ??
  process.env.DATABASE_URL_TEST ??
  "postgresql+psycopg://edt:edt@127.0.0.1:5434/edt_optim_test";
