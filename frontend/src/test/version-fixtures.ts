/** Versions of data/samples/mini.json, for the versions tests. */
import type { Change, Term, VersionDetail } from "@/api/client";

import { E, MINI, VALID, run } from "./timetable-fixtures";

export const TERM: Term = {
  id: "t1",
  label: "2025-2026 S1",
  starts_on: "2025-09-15",
  ends_on: null,
  holiday_weeks: [],
  created_at: "2025-09-01T08:00:00Z",
};

export function version(overrides: Partial<VersionDetail> = {}): VersionDetail {
  return {
    id: "v2",
    term_id: TERM.id,
    number: 2,
    status: "draft",
    revision: 0,
    source_run_id: "run-1",
    parent_version_id: "v1",
    note: null,
    created_by: "Admin",
    created_at: "2026-12-12T10:00:00Z",
    published_by: null,
    published_at: null,
    score_total: 76,
    weeks: 1,
    from_scenario: false,
    score: run().score!,
    scenario_changes: [],
    ...overrides,
  };
}

export const PUBLISHED = version({
  id: "v1",
  number: 1,
  status: "published",
  parent_version_id: null,
  published_by: "Admin",
  published_at: "2026-12-12T09:30:00Z",
});

/** L2#0 moved from Monday 10:15 to Wednesday 10:15; L4 given to T3 (both sessions). */
export const CHANGES: Change[] = [
  {
    kind: "changed",
    lesson_id: "L2",
    subject_id: "FR",
    moved: true,
    room_changed: false,
    teacher_changed: false,
    before: {
      session_index: 0,
      day: "MON",
      start_period: 1,
      duration: 1,
      week: null,
      room_id: "R1",
      teacher_id: "T2",
    },
    after: {
      session_index: 0,
      day: "WED",
      start_period: 1,
      duration: 1,
      week: null,
      room_id: "R1",
      teacher_id: "T2",
    },
    group_ids: ["G1"],
    teacher_ids: ["T2"],
  },
  ...[0, 1].map((i): Change => ({
    kind: "changed",
    lesson_id: "L4",
    subject_id: "MATH",
    moved: false,
    room_changed: false,
    teacher_changed: true,
    before: {
      session_index: i,
      day: i ? "TUE" : "MON",
      start_period: 2,
      duration: 1,
      week: null,
      room_id: "R1",
      teacher_id: "T1",
    },
    after: {
      session_index: i,
      day: i ? "TUE" : "MON",
      start_period: 2,
      duration: 1,
      week: null,
      room_id: "R1",
      teacher_id: "T3",
    },
    group_ids: ["G2"],
    teacher_ids: ["T1", "T3"],
  })),
];

const V = `/establishments/${E}/versions`;

/** API routes of a draft v2 revising the published v1. */
export function versionRoutes(draft = version(), changes = CHANGES) {
  return [
    { path: `/establishments/${E}/terms`, body: [TERM] },
    { path: V, body: [draft, PUBLISHED] },
    { path: `${V}/${draft.id}`, body: draft },
    { path: `${V}/${draft.id}/instance`, body: MINI },
    { path: `${V}/${draft.id}/assignments`, body: VALID },
    { path: `${V}/${draft.id}/edits`, body: [] },
    { path: `${V}/${PUBLISHED.id}/instance`, body: MINI },
    {
      path: `${V}/${draft.id}/diff`,
      body: { version_id: draft.id, against_id: PUBLISHED.id, changes },
    },
    { path: `/establishments/${E}/subject-colours`, body: [] },
  ];
}
