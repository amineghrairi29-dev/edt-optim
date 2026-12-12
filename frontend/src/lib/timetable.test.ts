import { describe, expect, it } from "vitest";

import { MINI, VALID, compact } from "@/test/timetable-fixtures";

import {
  defaultView,
  fromAssignments,
  fromCompact,
  gridRows,
  inView,
  lessonsById,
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
  const lessons = lessonsById(MINI);
  const placements = fromAssignments(VALID);

  it("filters sessions by group, teacher or room", () => {
    const shown = (kind: "group" | "teacher" | "room", id: string) =>
      placements.filter((p) => inView(lessons, p, { kind, id })).map((p) => p.lessonId);

    expect(shown("group", "G1")).toEqual(["L1", "L1", "L2", "L2", "L3"]);
    expect(shown("teacher", "T3")).toEqual(["L3", "L6"]);
    expect(shown("room", "LAB")).toEqual(["L3", "L6"]);
  });

  it("shows no session in a room view while rooms are pending", () => {
    const slotsOnly = fromCompact(compact(VALID, false));

    expect(roomsPending(slotsOnly)).toBe(true);
    expect(roomsPending(placements)).toBe(false);
    expect(slotsOnly.some((p) => inView(lessons, p, { kind: "room", id: "R1" }))).toBe(false);
  });

  it("falls back to the first group when the view no longer exists", () => {
    expect(defaultView(MINI)).toEqual({ kind: "group", id: "G1" });
    expect(resolveView(MINI, { kind: "teacher", id: "T2" })).toEqual({ kind: "teacher", id: "T2" });
    expect(resolveView(MINI, { kind: "teacher", id: "gone" })).toEqual({ kind: "group", id: "G1" });
  });
});
