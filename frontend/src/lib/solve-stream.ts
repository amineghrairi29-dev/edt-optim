/**
 * State of a generation followed over SSE (GET .../solves/{id}/events), as a pure reducer.
 *
 * Events: `state` (the run as stored, with the last progress and whether a solve worker is
 * running), `status` (started), `progress` (an improving solution, sometimes with its
 * sessions), `worker` (a solve worker appeared or vanished while the run waits) and `final`. Every event but `state`
 * carries a stream id ("ms-seq"); an event at or before the last id seen is a repeat (the API
 * may send one again after a reconnection) and is ignored.
 */
import type { JobStatus, SolveRun, SolveStatus } from "@/api/client";

import { fromCompact, type CompactAssignment, type Placement } from "./timetable";

export type ProgressEvent = {
  mode: string;
  elapsed_s: number;
  objective_value: number;
  best_bound: number;
  gap_pct: number;
  solution_count: number;
  assignments?: CompactAssignment[];
};

export type FinalEvent = {
  job_status: JobStatus;
  status: SolveStatus | null;
  reason: string | null;
  objective_value: number | null;
  best_bound: number | null;
  error: string | null;
};

export type Connection = "connecting" | "open" | "reconnecting" | "closed";

export type StreamState = {
  connection: Connection;
  jobStatus: JobStatus | null;
  progress: ProgressEvent | null;
  /** Sessions of the latest snapshot, in the order they arrived. */
  placements: Placement[] | null;
  /** Number of snapshots received: each one is a step of the animation. */
  snapshots: number;
  final: FinalEvent | null;
  lastEventId: string | null;
  /** A worker reads the solve queue (null: not known yet). False: a queued run never starts. */
  solveWorker: boolean | null;
};

export const initialStream: StreamState = {
  connection: "connecting",
  jobStatus: null,
  progress: null,
  placements: null,
  snapshots: 0,
  final: null,
  lastEventId: null,
  solveWorker: null,
};

export type StreamAction =
  | { type: "open" }
  | { type: "lost" }
  | { type: "closed" }
  | { type: "event"; name: string; data: string; id: string };

/** Order of two Redis stream ids "ms-seq" (negative: a before b). */
export function compareIds(a: string, b: string): number {
  const [am = 0, as = 0] = a.split("-").map(Number);
  const [bm = 0, bs = 0] = b.split("-").map(Number);
  return am !== bm ? am - bm : as - bs;
}

function withProgress(state: StreamState, progress: ProgressEvent | null): StreamState {
  if (!progress) return state;
  // An older progress (replayed after a reconnection, behind the state's last one): skip it.
  if (state.progress && progress.elapsed_s < state.progress.elapsed_s) return state;
  const next = { ...state, progress };
  if (!progress.assignments) return next;
  return { ...next, placements: fromCompact(progress.assignments), snapshots: state.snapshots + 1 };
}

export function streamReducer(state: StreamState, action: StreamAction): StreamState {
  switch (action.type) {
    case "open":
      return state.final ? state : { ...state, connection: "open" };
    case "lost":
      return state.final ? state : { ...state, connection: "reconnecting" };
    case "closed":
      return { ...state, connection: "closed" };
    case "event":
      break;
  }
  const { name, id } = action;
  if (id) {
    if (state.lastEventId && compareIds(id, state.lastEventId) <= 0) return state;
    state = { ...state, lastEventId: id };
  }
  const data: unknown = JSON.parse(action.data);
  switch (name) {
    case "state": {
      const { run, progress, solve_worker } = data as {
        run: SolveRun;
        progress: ProgressEvent | null;
        solve_worker?: boolean;
      };
      return withProgress(
        {
          ...state,
          jobStatus: state.final ? state.jobStatus : run.job_status,
          solveWorker: solve_worker ?? state.solveWorker,
        },
        progress,
      );
    }
    case "status":
      // Started: a worker took it, whatever an earlier check said.
      return {
        ...state,
        jobStatus: (data as { job_status: JobStatus }).job_status,
        solveWorker: true,
      };
    case "worker":
      return { ...state, solveWorker: (data as { solve_worker: boolean }).solve_worker };
    case "progress":
      return withProgress({ ...state, jobStatus: "running" }, data as ProgressEvent);
    case "final": {
      const final = data as FinalEvent;
      return { ...state, final, jobStatus: final.job_status, connection: "closed" };
    }
    default:
      return state;
  }
}
