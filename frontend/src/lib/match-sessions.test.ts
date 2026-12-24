import { describe, expect, it } from "vitest";

import type { Day } from "@/api/client";
import { MINI } from "@/test/timetable-fixtures";

import { matchSessions, staggerMs, viewTransition, type KeyedPlacement } from "./match-sessions";
import { inView, timetableIndex, type Placement, type View } from "./timetable";

const p = (
  lessonId: string,
  sessionIndex: number,
  day: Day,
  start: number,
  roomId: string | null = "R1",
): Placement => ({ lessonId, sessionIndex, day, start, roomId, week: null });

const keysOf = (tiles: readonly KeyedPlacement[]) =>
  tiles.map((t) => `${t.key}:${t.day}${t.start}`);

describe("matchSessions", () => {
  it("first solution: each session gets its own key, in order of arrival", () => {
    const tiles = matchSessions(
      [],
      [p("L2", 0, "MON", 1), p("L1", 0, "MON", 0), p("L1", 1, "TUE", 0)],
    );

    expect(keysOf(tiles)).toEqual(["L2#0:MON1", "L1#0:MON0", "L1#1:TUE0"]);
  });

  it("a session that stays keeps its tile even when its index changes", () => {
    // L1 had MON and WED. MON moves to FRI: indices are renumbered (WED becomes #0).
    const before = matchSessions([], [p("L1", 0, "MON", 0), p("L1", 1, "WED", 0)]);
    const after = matchSessions(before, [p("L1", 0, "WED", 0), p("L1", 1, "FRI", 0)]);

    expect(keysOf(after)).toEqual(["L1#1:WED0", "L1#0:FRI0"]);
    // One tile slides (MON -> FRI), the WED one does not move.
    expect(viewTransition(before, after)).toEqual({ entered: [], left: [], moved: ["L1#0"] });
  });

  it("moved sessions of a lesson are paired in week order", () => {
    const before = matchSessions(
      [],
      [p("L1", 0, "MON", 0), p("L1", 1, "TUE", 0), p("L1", 2, "THU", 0)],
    );
    const after = matchSessions(before, [
      p("L1", 0, "MON", 1),
      p("L1", 1, "WED", 0),
      p("L1", 2, "THU", 0),
    ]);

    expect(keysOf(after)).toEqual(["L1#0:MON1", "L1#1:WED0", "L1#2:THU0"]);
    expect(viewTransition(before, after).moved).toEqual(["L1#0", "L1#1"]);
  });

  it("rooms arriving at the end do not move any tile", () => {
    const slots = matchSessions([], [p("L1", 0, "MON", 0, null), p("L3", 0, "WED", 0, null)]);
    const rooms = matchSessions(slots, [p("L1", 0, "MON", 0, "R1"), p("L3", 0, "WED", 0, "LAB")]);

    expect(rooms.map((t) => t.key)).toEqual(slots.map((t) => t.key));
    expect(viewTransition(slots, rooms)).toEqual({ entered: [], left: [], moved: [] });
  });
});

describe("view transitions", () => {
  const index = timetableIndex(MINI);
  const visible = (tiles: readonly KeyedPlacement[], view: View) =>
    tiles.filter((t) => inView(index, t, view));

  it("a tile changing room leaves one room view and joins the other", () => {
    // L1#0 stays on MON 0 but changes room (R1 -> LAB); L4#0 changes slot in R1.
    // (Room compatibility does not matter here: only positions are compared.)
    const before = matchSessions([], [p("L1", 0, "MON", 0, "R1"), p("L4", 0, "MON", 2, "R1")]);
    const after = matchSessions(before, [p("L1", 0, "MON", 0, "LAB"), p("L4", 0, "TUE", 2, "R1")]);
    const r1: View = { kind: "room", id: "R1" };
    const lab: View = { kind: "room", id: "LAB" };

    // Same key: in the group view it would not move at all.
    expect(after[0]?.key).toBe(before[0]?.key);
    expect(viewTransition(visible(before, r1), visible(after, r1))).toEqual({
      entered: [],
      left: ["L1#0"], // fades out of R1
      moved: ["L4#0"], // slides within R1
    });
    expect(viewTransition(visible(before, lab), visible(after, lab))).toEqual({
      entered: ["L1#0"], // flips into LAB
      left: [],
      moved: [],
    });
    const g1: View = { kind: "group", id: "G1" };
    expect(viewTransition(visible(before, g1), visible(after, g1))).toEqual({
      entered: [],
      left: [],
      moved: [],
    });
  });

  it("in a teacher view a tile only slides: a lesson keeps its teacher", () => {
    const before = matchSessions([], [p("L1", 0, "MON", 0)]);
    const after = matchSessions(before, [p("L1", 0, "THU", 1)]);
    const t1: View = { kind: "teacher", id: "T1" };

    expect(viewTransition(visible(before, t1), visible(after, t1))).toEqual({
      entered: [],
      left: [],
      moved: ["L1#0"],
    });
  });

  it("rooms arriving in a room view: every tile enters, in order of arrival", () => {
    const slots = matchSessions([], [p("L3", 0, "WED", 0, null), p("L6", 0, "WED", 2, null)]);
    const rooms = matchSessions(slots, [p("L6", 0, "WED", 2, "LAB"), p("L3", 0, "WED", 0, "LAB")]);
    const lab: View = { kind: "room", id: "LAB" };

    expect(viewTransition(visible(slots, lab), visible(rooms, lab)).entered).toEqual([
      "L6#0",
      "L3#0",
    ]);
  });

  it("staggers appearances between 40 and 110 ms", () => {
    expect(staggerMs(1)).toBe(0);
    expect(staggerMs(5)).toBe(110);
    expect(staggerMs(20)).toBe(60);
    expect(staggerMs(190)).toBe(40);
  });
});
