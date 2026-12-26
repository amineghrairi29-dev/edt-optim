/**
 * Pure model of the timetable screen: grid rows (periods and break bands), views (by group,
 * teacher or room) and placed sessions. No React here: everything is tested on its own.
 */
import type { Assignment, Day, Instance, Lesson, TimeGrid, Week } from "@/api/client";

export type ViewKind = "group" | "teacher" | "room";
export const VIEW_KINDS: readonly ViewKind[] = ["group", "teacher", "room"];
export type View = { kind: ViewKind; id: string };

/** A placed session. `roomId` is null during the slot phase of a generation; `week` is
 * A or B for a session held every other week, null for one held every week. */
export type Placement = {
  lessonId: string;
  sessionIndex: number;
  day: Day;
  start: number;
  roomId: string | null;
  week: Week | null;
};

/** Compact form of the SSE `progress.assignments`:
 * [lesson, index, day, start, room | null, week | null] (no week before step A2). */
export type CompactAssignment =
  | [string, number, Day, number, string | null]
  | [string, number, Day, number, string | null, Week | null];

export function fromCompact(rows: readonly CompactAssignment[]): Placement[] {
  return rows.map(([lessonId, sessionIndex, day, start, roomId, week]) => ({
    lessonId,
    sessionIndex,
    day,
    start,
    roomId,
    week: week ?? null,
  }));
}

export function fromAssignments(rows: readonly Assignment[]): Placement[] {
  return rows.map((a) => ({
    lessonId: a.lesson_id,
    sessionIndex: a.session_index,
    day: a.day,
    start: a.start_period,
    roomId: a.room_id,
    week: a.week ?? null,
  }));
}

export const sessionKey = (lessonId: string, sessionIndex: number) => `${lessonId}#${sessionIndex}`;

export const durationOf = (lesson: Pick<Lesson, "duration">) => lesson.duration ?? 1;

// --- grid --------------------------------------------------------------------------------

/** Rows under the day headers: a break band before each block but the first, then periods. */
export type GridRow = { kind: "break"; beforePeriod: number } | { kind: "period"; period: number };

export function gridRows(grid: Pick<TimeGrid, "periods">): GridRow[] {
  const rows: GridRow[] = [];
  grid.periods.forEach((period, index) => {
    if (index > 0 && period.starts_block) rows.push({ kind: "break", beforePeriod: index });
    rows.push({ kind: "period", period: index });
  });
  return rows;
}

/** CSS grid line of each period (line 1 is the day header row). */
export function periodLines(rows: readonly GridRow[]): Map<number, number> {
  const lines = new Map<number, number>();
  rows.forEach((row, index) => {
    if (row.kind === "period") lines.set(row.period, index + 2);
  });
  return lines;
}

/** "08:30:00" -> "08:30". */
export const hhmm = (time: string) => time.slice(0, 5);

// --- views -------------------------------------------------------------------------------

export type ViewOption = { id: string; label: string };

export function viewOptions(instance: Instance, kind: ViewKind): ViewOption[] {
  const list =
    kind === "group" ? instance.groups : kind === "teacher" ? instance.teachers : instance.rooms;
  return list.map((item) => ({ id: item.id, label: item.name ? item.name : item.id }));
}

/** The first group (else teacher, else room) of the instance. */
export function defaultView(instance: Instance): View | null {
  for (const kind of VIEW_KINDS) {
    const first = viewOptions(instance, kind)[0];
    if (first) return { kind, id: first.id };
  }
  return null;
}

/** The view if it still exists in this instance, else the default one. */
export function resolveView(instance: Instance, view: View | null): View | null {
  if (view && viewOptions(instance, view.kind).some((o) => o.id === view.id)) return view;
  return defaultView(instance);
}

function lessonsById(instance: Instance): Map<string, Lesson> {
  return new Map(instance.lessons.map((lesson) => [lesson.id, lesson]));
}

/** Lessons, and who belongs to whom: section -> groups -> subgroups. */
export function timetableIndex(instance: Instance) {
  const sectionOf = new Map(instance.groups.map((g) => [g.id, g.section_id]));
  const groupOf = new Map((instance.subgroups ?? []).map((u) => [u.id, u.group_id]));
  const subgroupsOf = new Map<string, string[]>();
  for (const u of instance.subgroups ?? [])
    subgroupsOf.set(u.group_id, [...(subgroupsOf.get(u.group_id) ?? []), u.id]);
  return { lessons: lessonsById(instance), sectionOf, groupOf, subgroupsOf };
}
export type TimetableIndex = ReturnType<typeof timetableIndex>;

/** Whether a lesson's audience includes group `groupId`: the group itself, its section,
 * or one of its subgroups. */
function coversGroup(index: TimetableIndex, lesson: Lesson, groupId: string): boolean {
  if (lesson.group_id) return lesson.group_id === groupId;
  if (lesson.section_id) return index.sectionOf.get(groupId) === lesson.section_id;
  return !!lesson.subgroup_id && index.groupOf.get(lesson.subgroup_id) === groupId;
}

/** Whether a session shows in a view. In a room view, a session without a room does not. */
export function inView(index: TimetableIndex, placement: Placement, view: View): boolean {
  const lesson = index.lessons.get(placement.lessonId);
  if (!lesson) return false;
  if (view.kind === "group") return coversGroup(index, lesson, view.id);
  if (view.kind === "teacher") return lesson.teacher_id === view.id;
  return placement.roomId === view.id;
}

/** In a group view, the lane of a subgroup's session (A beside B), else null (whole width). */
export function laneOf(
  index: TimetableIndex,
  lesson: Lesson,
  view: View,
): { index: number; count: number } | null {
  if (view.kind !== "group" || !lesson.subgroup_id) return null;
  const lanes = index.subgroupsOf.get(view.id) ?? [];
  const at = lanes.indexOf(lesson.subgroup_id);
  return lanes.length > 1 && at >= 0 ? { index: at, count: lanes.length } : null;
}

/** True when rooms are not assigned yet (slot phase): a room view would be empty. */
export function roomsPending(placements: readonly Placement[]): boolean {
  return placements.length > 0 && placements.every((p) => p.roomId === null);
}

/** Names for display; an unknown id (never expected) shows as itself. */
export function namesOf(instance: Instance) {
  const name = (list: readonly { id: string; name?: string | null }[]) =>
    new Map(list.map((item) => [item.id, item.name ? item.name : item.id]));
  const subjects = name(instance.subjects);
  const teachers = name(instance.teachers);
  const sections = name(instance.sections ?? []);
  const groups = name(instance.groups);
  const subgroups = name(instance.subgroups ?? []);
  const rooms = name(instance.rooms);
  const lessons = new Map(instance.lessons.map((lesson) => [lesson.id, lesson]));
  const audience = (lesson: Pick<Lesson, "section_id" | "group_id" | "subgroup_id">) =>
    lesson.section_id
      ? (sections.get(lesson.section_id) ?? lesson.section_id)
      : lesson.subgroup_id
        ? (subgroups.get(lesson.subgroup_id) ?? lesson.subgroup_id)
        : (groups.get(lesson.group_id ?? "") ?? lesson.group_id ?? "");
  return {
    subject: (id: string) => subjects.get(id) ?? id,
    teacher: (id: string) => teachers.get(id) ?? id,
    group: (id: string) => groups.get(id) ?? id,
    room: (id: string) => rooms.get(id) ?? id,
    /** The name of a lesson's audience: its section, group or subgroup. */
    audience,
    /** A group, subgroup or section by its id. */
    audienceById: (id: string) => groups.get(id) ?? subgroups.get(id) ?? sections.get(id) ?? id,
    /** A lesson as "subject · audience". */
    lesson: (id: string) => {
      const lesson = lessons.get(id);
      return lesson
        ? `${subjects.get(lesson.subject_id) ?? lesson.subject_id} · ${audience(lesson)}`
        : id;
    },
  };
}
export type Names = ReturnType<typeof namesOf>;
