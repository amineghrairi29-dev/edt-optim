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
export type SessionRoomKinds = Schemas["SessionRoomKinds"];
export type SemesterSettings = Schemas["SemesterSettings"];
export type Rhythm = Schemas["Rhythm"];
export type Week = Schemas["Week"];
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
export type NamingChoices = Schemas["NamingChoices"];
export type NamingReport = Schemas["NamingReport"];
export type GroupAlias = Schemas["GroupAliasRead"];
export type ExportRequest = Schemas["ExportRequest"];
export type ExportJob = Schemas["ExportJob"];
export type Me = Schemas["Me"];
export type Role = Schemas["Role"];
export type Member = Schemas["MemberRead"];
export type LinkCreated = Schemas["LinkCreated"];
export type LinkInfo = Schemas["LinkInfo"];
export type Term = Schemas["TermRead"];
export type Version = Schemas["VersionSummary"];
export type Dashboard = Schemas["Dashboard"];
export type SlotUse = Schemas["SlotUseRead"];
export type TeacherLoad = Schemas["TeacherLoadRead"];
export type DashboardScenario = Schemas["DashboardScenario"];
export type Scenario = Schemas["ScenarioSummary"];
export type ScenarioDetail = Schemas["ScenarioRead"];
export type ScenarioChange = ScenarioDetail["changes"][number];
export type ScenarioComparison = Schemas["ScenarioComparison"];
export type ScenarioSolves = Schemas["ScenarioSolves"];
export type IndicatorDelta = Schemas["IndicatorDelta"];
export type Diagnosis = Schemas["Diagnosis"];
export type Cause = Schemas["CauseRead"];
export type DaySlot = Schemas["DaySlot"];
export type NlpInterpretation = Schemas["NlpInterpretationRead"];
export type NlpQuestion = Schemas["Question"];
export type NlpDecision = Schemas["NlpDecisions"]["decisions"][number];
export type NlpSettings = Schemas["NlpSettings"];
export type VersionDetail = Schemas["VersionRead"];
export type VersionStatus = Schemas["VersionStatus"];
export type VersionDiff = Schemas["VersionDiff"];
export type Change = Schemas["Change"];
export type ChangePlacement = Schemas["Placement"];
export type Edit = Schemas["Edit"];
export type EditKind = Schemas["EditKind"];
export type EditRead = Schemas["EditRead"];
export type EditPreview = Schemas["EditPreview"];
export type Effect = Schemas["Effect"];
export type PublicLink = Schemas["PublicLinkRead"];
export type PublicIndex = Schemas["PublicIndex"];
export type PublicGroup = Schemas["PublicGroup"];
export type PublicTimetable = Schemas["PublicTimetable"];
export type PublicSession = Schemas["PublicSession"];
export type PublicChange = Schemas["PublicChange"];
export type PublicPlacement = Schemas["PublicPlacement"];
export type PublicWeek = Schemas["PublicWeek"];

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

/** Cookie set by the API at sign-in: its value goes back in the X-CSRF-Token header. */
const CSRF_COOKIES = ["__Host-edt_csrf", "edt_csrf"];
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
/** Answers 401 as part of their normal work: no redirection to the login page. */
const OWN_401 = ["/auth/login", "/auth/links/", "/auth/signup"];

export function csrfToken(
  cookies: string = typeof document === "undefined" ? "" : document.cookie,
) {
  for (const part of cookies.split(";")) {
    const [name, ...value] = part.trim().split("=");
    if (name && CSRF_COOKIES.includes(name)) return decodeURIComponent(value.join("="));
  }
  return null;
}

/** A local path to come back to after signing in, never another site (open redirect). */
export function safeNext(next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) {
    return "/";
  }
  return next;
}

/** The session expired or was revoked: go to the login page, then come back here. */
function redirectToLogin() {
  if (typeof window === "undefined" || window.location.pathname === "/login") return;
  const here = window.location.pathname + window.location.search + window.location.hash;
  // A full load, not the router: nothing of the expired session stays in memory.
  window.location.assign(here === "/" ? "/login" : `/login?next=${encodeURIComponent(here)}`);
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

api.use({
  onRequest({ request }) {
    if (SAFE_METHODS.has(request.method)) return request;
    const token = csrfToken();
    if (token) request.headers.set("X-CSRF-Token", token);
    return request;
  },
  onResponse({ request, response }) {
    const path = new URL(request.url).pathname.replace(/^\/api/, "");
    if (response.status === 401 && !OWN_401.some((p) => path.startsWith(p))) redirectToLogin();
    return response;
  },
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
