/** Solve runs as the timetable screen sees them (pure helpers, tested on their own). */
import type { JobStatus, SolveRun, SolveStatus } from "@/api/client";

export const ACTIVE: readonly JobStatus[] = ["queued", "running"];

export const isActive = (run: Pick<SolveRun, "job_status">) => ACTIVE.includes(run.job_status);

/** A finished run with stored sessions: succeeded, or cancelled after a solution. */
export const hasTimetable = (run: Pick<SolveRun, "job_status" | "status">) =>
  (run.job_status === "succeeded" || run.job_status === "cancelled") &&
  (run.status === "OPTIMAL" || run.status === "FEASIBLE");

/**
 * The run shown when none is chosen: the one in progress, else the latest succeeded run with
 * a timetable. `runs` is newest first, as the API lists them.
 */
export function pickRun(runs: readonly SolveRun[]): SolveRun | null {
  return (
    runs.find(isActive) ??
    runs.find((run) => run.job_status === "succeeded" && hasTimetable(run)) ??
    null
  );
}

export type DisplayStatus =
  "queued" | "running" | "optimal" | "done" | "infeasible" | "noSolution" | "failed" | "cancelled";

/** One word for a run: the job's life cycle first, then what the generation found. */
export function displayStatus(run: {
  job_status: JobStatus;
  status?: SolveStatus | null;
}): DisplayStatus {
  switch (run.job_status) {
    case "queued":
    case "running":
    case "failed":
    case "cancelled":
      return run.job_status;
    case "succeeded":
      if (run.status === "OPTIMAL") return "optimal";
      if (run.status === "FEASIBLE") return "done";
      if (run.status === "INFEASIBLE") return "infeasible";
      return "noSolution";
  }
}

/** Seconds between start and end, or null when the run did not both start and end. */
export function durationS(run: Pick<SolveRun, "started_at" | "finished_at">): number | null {
  if (!run.started_at || !run.finished_at) return null;
  const ms = Date.parse(run.finished_at) - Date.parse(run.started_at);
  return Number.isFinite(ms) ? Math.max(0, Math.round(ms / 100) / 10) : null;
}
