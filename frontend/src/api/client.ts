import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type ErrorItem = Schemas["ErrorItem"];
/** Problem details; `errors` is always present (possibly empty) once received. */
export type Problem = Schemas["Problem"] & { errors: ErrorItem[] };
export type TimeSlot = Schemas["TimeSlot"];
export type Day = Schemas["Day"];
export type TimeGrid = Schemas["TimeGrid"];
export type Weights = Schemas["Weights"];
export type Establishment = Schemas["EstablishmentRead"];
export type ValidationReport = Schemas["ValidationReport"];
export type Instance = Schemas["Instance"];
export type Lesson = Schemas["Lesson"];
export type SolveRun = Schemas["SolveRunSummary"];
export type SolveRunDetail = Schemas["SolveRunRead"];
export type JobStatus = Schemas["JobStatus"];
export type SolveStatus = Schemas["SolveStatus"];
export type Assignment = Schemas["Assignment"];
export type ScoreReport = Schemas["ScoreReport"];
export type Penalty = Schemas["Penalty"];
export type Criterion = Schemas["Criterion"];
export type ExcelPreview = Schemas["ExcelPreview"];
export type SheetIssue = Schemas["SheetIssue"];
export type ExportRequest = Schemas["ExportRequest"];
export type ExportJob = Schemas["ExportJob"];

/** An API answer other than 2xx, as RFC 9457 problem details (or built from the status). */
export class ApiProblem extends Error {
  readonly status: number;
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail);
    this.name = "ApiProblem";
    this.status = problem.status;
    this.problem = problem;
  }
}

function isProblem(value: unknown): value is Schemas["Problem"] {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as Schemas["Problem"]).status === "number" &&
    typeof (value as Schemas["Problem"]).detail === "string"
  );
}

/**
 * The single typed client. Requests go through the Next.js rewrite /api -> FastAPI, on the
 * page's own origin. It is only called in the browser (TanStack Query, event handlers).
 */
export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "http://127.0.0.1/api" : `${window.location.origin}/api`,
  // Read fetch at call time, so tests can replace it.
  fetch: (request) => globalThis.fetch(request),
});

/** Returns the data of an openapi-fetch result, or throws ApiProblem. */
export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let result: { data?: T; error?: unknown; response: Response };
  try {
    result = await call;
  } catch (cause) {
    throw new ApiProblem({
      type: "/problems/network",
      title: "Network error",
      status: 0,
      detail: cause instanceof Error ? cause.message : String(cause),
      errors: [],
    });
  }
  const { data, error, response } = result;
  if (response.ok) return data as T;
  if (isProblem(error)) throw new ApiProblem({ ...error, errors: error.errors ?? [] });
  throw new ApiProblem({
    type: "/problems/http",
    title: response.statusText || "Error",
    status: response.status,
    detail: typeof error === "string" ? error : response.statusText,
    errors: [],
  });
}
