/** Runs of data/samples/mini.json, for the timetable tests. */
import type { Assignment, Instance, SolveRunDetail } from "@/api/client";
import type { CompactAssignment } from "@/lib/timetable";
import { mockApi } from "@/test/render";
import mini from "../../../data/samples/mini.json";

export const MINI = mini as unknown as Instance;
export const E = "e1";

const a = (
  lesson_id: string,
  session_index: number,
  day: Assignment["day"],
  start_period: number,
  room_id: string,
): Assignment => ({ lesson_id, session_index, day, start_period, room_id });

/** The hand-checked timetable of backend/tests/test_verify.py (score 76). */
export const VALID: Assignment[] = [
  a("L1", 0, "MON", 0, "R1"),
  a("L1", 1, "TUE", 0, "R1"),
  a("L2", 0, "MON", 1, "R1"),
  a("L2", 1, "TUE", 1, "R1"),
  a("L3", 0, "WED", 0, "LAB"),
  a("L4", 0, "MON", 2, "R1"),
  a("L4", 1, "TUE", 2, "R1"),
  a("L5", 0, "MON", 3, "R1"),
  a("L5", 1, "TUE", 3, "R1"),
  a("L6", 0, "WED", 2, "LAB"),
];

export const compact = (rows: readonly Assignment[], rooms = true): CompactAssignment[] =>
  rows.map((r) => [r.lesson_id, r.session_index, r.day, r.start_period, rooms ? r.room_id : null]);

export function run(overrides: Partial<SolveRunDetail> = {}): SolveRunDetail {
  return {
    id: "run-1",
    kind: "regular",
    scenario_id: null,
    job_status: "succeeded",
    requested_mode: "auto",
    params: { time_limit_s: 60, seed: 0, num_workers: 8 },
    mode: "two_phase",
    fallback_used: false,
    status: "OPTIMAL",
    reason: null,
    objective_value: 76,
    best_bound: 76,
    gap_pct: 0,
    weeks: 1,
    error: null,
    created_at: "2026-12-12T09:00:00Z",
    started_at: "2026-12-12T09:00:01Z",
    finished_at: "2026-12-12T09:00:04.5Z",
    stats: null,
    score: {
      total: 76,
      weeks: 1,
      criteria: [
        { criterion: "TEACHER_GAP", weight: 6, count: 4, penalty: 24 },
        { criterion: "TEACHER_DAY", weight: 8, count: 5, penalty: 40 },
        { criterion: "TEACHER_AVOID", weight: 4, count: 1, penalty: 4 },
        { criterion: "LESSON_SPREAD", weight: 2, count: 4, penalty: 8 },
      ],
      penalties: [
        {
          criterion: "TEACHER_AVOID",
          message: "teacher 'T2' teaches L5#0 on avoided slot MON period 3",
          teacher_id: "T2",
          day: "MON",
          period: 3,
          sessions: [{ lesson_id: "L5", session_index: 0 }],
        },
        {
          criterion: "TEACHER_GAP",
          message: "teacher 'T1' has a gap on MON period 1",
          teacher_id: "T1",
          day: "MON",
          period: 1,
          sessions: [
            { lesson_id: "L1", session_index: 0 },
            { lesson_id: "L4", session_index: 0 },
          ],
        },
      ],
    },
    ...overrides,
  };
}

/** API routes of a stored run (for mockApi). */
export function storedRunRoutes(detail: SolveRunDetail, assignments: Assignment[] = VALID) {
  const base = `/establishments/${E}/solves/${detail.id}`;
  return [
    { path: base, body: detail },
    { path: `${base}/instance`, body: MINI },
    { path: `${base}/assignments`, body: assignments },
  ];
}

export const LIST = `/establishments/${E}/solves`;
export const BASE = `${LIST}/live`;

export const progress = (
  elapsed: number,
  objective: number,
  assignments = compact(VALID, false),
) => ({
  mode: "two_phase",
  elapsed_s: elapsed,
  objective_value: objective,
  best_bound: 0,
  gap_pct: 100,
  solution_count: 3,
  assignments,
});

/** A run in progress, its routes, and how to end it (the API then stores the result). */
export function liveRun(jobStatus: "queued" | "running" = "running") {
  const active = run({
    id: "live",
    job_status: jobStatus,
    status: null,
    objective_value: null,
    score: null,
    finished_at: null,
  });
  const detail = { path: BASE, body: active as unknown };
  const list = { path: LIST, body: [active] as unknown };
  const stored = { path: `${BASE}/assignments`, body: VALID as unknown };
  const api = mockApi([
    list,
    detail,
    { path: `${BASE}/instance`, body: MINI },
    stored,
    { method: "POST", path: `${BASE}/cancel`, status: 202, body: active },
  ]);
  const finish = (overrides: Parameters<typeof run>[0] = {}, assignments = VALID) => {
    const done = run({ id: "live", ...overrides });
    stored.body = assignments;
    detail.body = done;
    list.body = [done];
  };
  return { api, finish };
}
