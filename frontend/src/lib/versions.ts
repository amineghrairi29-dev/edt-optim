import type { Change, ChangePlacement, Instance, Version } from "@/api/client";

import { hhmm } from "./timetable";

export type ChangeLabel = "added" | "removed" | "moved" | "room" | "teacher";

/** What happened to a session: added, removed, or what changed (several at once). */
export function changeLabels(change: Change): ChangeLabel[] {
  if (change.kind === "added") return ["added"];
  if (change.kind === "removed") return ["removed"];
  const labels: ChangeLabel[] = [];
  if (change.moved) labels.push("moved");
  if (change.room_changed) labels.push("room");
  if (change.teacher_changed) labels.push("teacher");
  return labels;
}

/** Changes counted by label (a session moved to another room counts twice). */
export function countLabels(changes: readonly Change[]): Record<ChangeLabel, number> {
  const counts: Record<ChangeLabel, number> = {
    added: 0,
    removed: 0,
    moved: 0,
    room: 0,
    teacher: 0,
  };
  for (const change of changes) for (const label of changeLabels(change)) counts[label] += 1;
  return counts;
}

/** Changes grouped by group (or teacher) id, in the order of the instance. */
export function groupChanges(
  changes: readonly Change[],
  ids: readonly string[],
  of: (change: Change) => readonly string[],
): { id: string; changes: Change[] }[] {
  return ids
    .map((id) => ({ id, changes: changes.filter((c) => of(c).includes(id)) }))
    .filter((entry) => entry.changes.length > 0);
}

/** Start time of a placement, from the grid. */
export function startTime(instance: Instance, placement: ChangePlacement): string {
  const period = instance.grid.periods[placement.start_period];
  return period ? hhmm(period.start) : String(placement.start_period);
}

/** The published version of a term, if any. */
export const publishedOf = (list: readonly Version[], termId: string) =>
  list.find((v) => v.term_id === termId && v.status === "published") ?? null;
