import type { ScenarioChange, TimeGrid, TimeSlot } from "@/api/client";

import { periodsOf } from "./natural-input";

interface TeacherSlots {
  id: string;
  unavailable?: TimeSlot[] | null;
  avoid?: TimeSlot[] | null;
}

const key = (s: TimeSlot) => `${s.day}:${s.period}`;

function union(a: readonly TimeSlot[], b: readonly TimeSlot[]) {
  const seen = new Map(a.map((s) => [key(s), s]));
  for (const s of b) seen.set(key(s), { day: s.day, period: s.period });
  return [...seen.values()];
}

/**
 * The teachers' new slots once accepted changes are added (teachers' page): one update per
 * teacher touched. Unavailable wins over avoid: a slot is never both.
 */
export function withTeacherChanges(
  teachers: readonly TeacherSlots[],
  changes: readonly ScenarioChange[],
  grid: TimeGrid,
): { id: string; unavailable: TimeSlot[]; avoid: TimeSlot[] }[] {
  const updates = new Map<string, { id: string; unavailable: TimeSlot[]; avoid: TimeSlot[] }>();
  for (const change of changes) {
    if (change.type !== "teacher_unavailable" && change.type !== "teacher_avoid") continue;
    const row = teachers.find((t) => t.id === change.teacher_id);
    if (!row) continue;
    const current = updates.get(row.id) ?? {
      id: row.id,
      unavailable: [...(row.unavailable ?? [])],
      avoid: [...(row.avoid ?? [])],
    };
    const slots = periodsOf(change.slots, grid);
    if (change.type === "teacher_unavailable")
      current.unavailable = union(current.unavailable, slots);
    else current.avoid = union(current.avoid, slots);
    const blocked = new Set(current.unavailable.map(key));
    current.avoid = current.avoid.filter((s) => !blocked.has(key(s)));
    updates.set(row.id, current);
  }
  return [...updates.values()];
}
