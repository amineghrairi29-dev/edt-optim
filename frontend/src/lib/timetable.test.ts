import { describe, expect, it } from "vitest";

import { MINI, VALID, compact } from "@/test/timetable-fixtures";

import {
  defaultView,
  fromAssignments,
  fromCompact,
  gridRows,
  inView,
  laneOf,
  namesOf,
  timetableIndex,
  periodLines,
  resolveView,
  roomsPending,
} from "./timetable";

describe("grid rows", () => {
  it("puts a break band before every block but the first", () => {
    expect(gridRows(MINI.grid)).toEqual([
      { kind: "period", period: 0 },
      { kind: "period", period: 1 },
      { kind: "break", beforePeriod: 2 },
      { kind: "period", period: 2 },
      { kind: "period", period: 3 },
    ]);
  });

  it("numbers period lines after the header row, skipping the band", () => {
    expect([...periodLines(gridRows(MINI.grid))]).toEqual([
      [0, 2],
      [1, 3],
      [2, 5],
      [3, 6],
    ]);
  });
});

describe("views", () => {
  const index = timetableIndex(MINI);
  const placements = fromAssignments(VALID);

  it("filters sessions by group, teacher or room", () => {
    const shown = (kind: "group" | "teacher" | "room", id: string) =>
      placements.filter((p) => inView(index, p, { kind, id })).map((p) => p.lessonId);

    expect(shown("group", "G1")).toEqual(["L1", "L1", "L2", "L2", "L3"]);
    expect(shown("teacher", "T3")).toEqual(["L3", "L6"]);
    expect(shown("room", "LAB")).toEqual(["L3", "L6"]);
  });

  it("shows no session in a room view while rooms are pending", () => {
    const slotsOnly = fromCompact(compact(VALID, false));

    expect(roomsPending(slotsOnly)).toBe(true);
    expect(roomsPending(placements)).toBe(false);
    expect(slotsOnly.some((p) => inView(index, p, { kind: "room", id: "R1" }))).toBe(false);
  });

  it("falls back to the first group when the view no longer exists", () => {
    expect(defaultView(MINI)).toEqual({ kind: "group", id: "G1" });
    expect(resolveView(MINI, { kind: "teacher", id: "T2" })).toEqual({ kind: "teacher", id: "T2" });
    expect(resolveView(MINI, { kind: "teacher", id: "gone" })).toEqual({ kind: "group", id: "G1" });
  });
});

describe("nested audiences", () => {
  const nested = {
    ...MINI,
    sections: [{ id: "L1", name: "L1 Gestion" }],
    groups: [
      { id: "G1", name: "G1", section_id: "L1" },
      { id: "G2", name: "G2", section_id: "L1", size: 20 },
    ],
    subgroups: [
      { id: "G1-A", name: "G1 A", group_id: "G1", size: 12 },
      { id: "G1-B", name: "G1 B", group_id: "G1", size: 11 },
    ],
    lessons: [
      { id: "C", section_id: "L1", subject_id: "MATH", teacher_id: "T1", sessions_per_week: 1 },
      { id: "TD", group_id: "G2", subject_id: "FR", teacher_id: "T2", sessions_per_week: 1 },
      {
        id: "TPA",
        subgroup_id: "G1-A",
        subject_id: "INFO",
        teacher_id: "T3",
        sessions_per_week: 1,
      },
      {
        id: "TPB",
        subgroup_id: "G1-B",
        subject_id: "INFO",
        teacher_id: "T3",
        sessions_per_week: 1,
      },
    ],
  } as unknown as typeof MINI;
  const index = timetableIndex(nested);
  const at = (lessonId: string) => ({
    lessonId,
    sessionIndex: 0,
    day: "MON" as const,
    start: 0,
    roomId: null,
    week: null,
  });
  const shown = (id: string) =>
    ["C", "TD", "TPA", "TPB"].filter((l) => inView(index, at(l), { kind: "group", id }));

  it("a group view shows its section's lectures and its subgroups' sessions", () => {
    expect(shown("G1")).toEqual(["C", "TPA", "TPB"]);
    expect(shown("G2")).toEqual(["C", "TD"]);
  });

  it("puts subgroups side by side, everything else across the column", () => {
    const view = { kind: "group" as const, id: "G1" };
    const lesson = (id: string) => index.lessons.get(id)!;
    expect(laneOf(index, lesson("TPA"), view)).toEqual({ index: 0, count: 2 });
    expect(laneOf(index, lesson("TPB"), view)).toEqual({ index: 1, count: 2 });
    expect(laneOf(index, lesson("C"), view)).toBeNull();
    expect(laneOf(index, lesson("TPA"), { kind: "teacher", id: "T3" })).toBeNull();
  });

  it("names a lesson by its audience", () => {
    const names = namesOf(nested);
    expect(names.audience({ section_id: "L1" })).toBe("L1 Gestion");
    expect(names.audience({ subgroup_id: "G1-B" })).toBe("G1 B");
    expect(names.audience({ group_id: "G2" })).toBe("G2");
  });

  it("names a lesson, a class and an unknown id", () => {
    const names = namesOf(nested);
    expect(names.lesson("C")).toBe("Mathématiques · L1 Gestion");
    expect(names.lesson("TPA")).toBe("Informatique · G1 A");
    expect(names.audienceById("G1-B")).toBe("G1 B");
    expect(names.audienceById("L1")).toBe("L1 Gestion");
    expect(names.lesson("NOPE")).toBe("NOPE");
    expect(names.teacher("T2")).toBe("Enseignant Français");
  });
});
