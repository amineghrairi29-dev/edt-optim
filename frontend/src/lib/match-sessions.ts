/**
 * Which tile is which between two solutions.
 *
 * The sessions of a lesson are interchangeable, and `session_index` is renumbered in
 * chronological order after each solution: if one session moves from Monday to Friday, every
 * later session of that lesson changes index. Keying tiles by (lesson, index) would make
 * several tiles slide for a single move. Instead, for each lesson:
 *
 *  1. a session still on the same slot keeps its tile (it does not move);
 *  2. the others take the remaining tiles of the lesson, both in week order (they slide);
 *  3. a session left over gets a new tile (it appears); a tile left over disappears.
 */
import type { Day } from "@/api/client";

import type { Placement } from "./timetable";

/** A session on the grid, with a key that stays the same while it moves. */
export type KeyedPlacement = Placement & { key: string };

const WEEK: readonly Day[] = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];
const slotOf = (p: Pick<Placement, "day" | "start">) => `${p.day}@${p.start}`;
const weekOrder = (a: Placement, b: Placement) =>
  WEEK.indexOf(a.day) - WEEK.indexOf(b.day) || a.start - b.start;

/** Keys for `next` (same order: the order of arrival), reusing those of `prev`. */
export function matchSessions(
  prev: readonly KeyedPlacement[],
  next: readonly Placement[],
): KeyedPlacement[] {
  const keys = new Map<Placement, string>();
  const byLesson = new Map<string, Placement[]>();
  for (const p of next) byLesson.set(p.lessonId, [...(byLesson.get(p.lessonId) ?? []), p]);
  const prevByLesson = new Map<string, KeyedPlacement[]>();
  for (const p of prev) {
    prevByLesson.set(p.lessonId, [...(prevByLesson.get(p.lessonId) ?? []), p]);
  }

  for (const [lessonId, sessions] of byLesson) {
    const free = [...(prevByLesson.get(lessonId) ?? [])];
    const taken = (tile: KeyedPlacement) => free.splice(free.indexOf(tile), 1);

    // 1. Same slot: same tile.
    const rest: Placement[] = [];
    for (const session of sessions) {
      const same = free.find((tile) => slotOf(tile) === slotOf(session));
      if (same) {
        keys.set(session, same.key);
        taken(same);
      } else rest.push(session);
    }
    // 2. Moved: pair the rest in week order.
    free.sort(weekOrder);
    const moved = [...rest].sort(weekOrder);
    const fresh: Placement[] = [];
    for (const session of moved) {
      const tile = free.shift();
      if (tile) keys.set(session, tile.key);
      else fresh.push(session);
    }
    // 3. New tiles: the session's own key if free, else the first unused one (never the key
    // of a tile that disappears: the new one would slide from there instead of appearing).
    const used = new Set([
      ...[...keys.values()].filter((k) => k.startsWith(`${lessonId}#`)),
      ...free.map((tile) => tile.key),
    ]);
    for (const session of fresh) {
      let key = `${lessonId}#${session.sessionIndex}`;
      for (let n = 0; used.has(key); n += 1) key = `${lessonId}#${n}`;
      used.add(key);
      keys.set(session, key);
    }
  }

  return next.map((p) => ({ ...p, key: keys.get(p) ?? `${p.lessonId}#${p.sessionIndex}` }));
}

export type ViewTransition = {
  /** Keys new in the view, in order of arrival. */
  entered: string[];
  /** Keys gone from the view (they fade out). */
  left: string[];
  /** Keys still in the view on another slot (they slide). */
  moved: string[];
};

/** What happens in one view between two solutions (each list holds tile keys). */
export function viewTransition(
  before: readonly KeyedPlacement[],
  after: readonly KeyedPlacement[],
): ViewTransition {
  const old = new Map(before.map((p) => [p.key, p]));
  const now = new Set(after.map((p) => p.key));
  const entered: string[] = [];
  const moved: string[] = [];
  for (const p of after) {
    const was = old.get(p.key);
    if (!was) entered.push(p.key);
    else if (slotOf(was) !== slotOf(p)) moved.push(p.key);
  }
  return { entered, left: before.filter((p) => !now.has(p.key)).map((p) => p.key), moved };
}

/** Delay between two appearing tiles: 40 to 110 ms, the whole wave within about 1.2 s. */
export function staggerMs(count: number): number {
  return count <= 1 ? 0 : Math.min(110, Math.max(40, Math.round(1200 / count)));
}
