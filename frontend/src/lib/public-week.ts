/** Which sessions a public page shows for a week, from the server's term calendar. */
import type { Day, PublicSession, PublicTimetable, Week } from "@/api/client";

export type Shown = "current" | "next" | "all";

/** The week letter shown: this week's, the next teaching week's, or none (every session). */
export function letterOf(page: PublicTimetable, shown: Shown): Week | null {
  if (shown === "all" || page.week === null) return null;
  const week = shown === "current" ? page.week.current : page.week.next;
  return week?.week ?? null;
}

/** What to show first: this week while classes run, else the week they resume. */
export function defaultShown(page: PublicTimetable): Shown {
  if (page.week === null) return "all";
  if (page.week.phase === "teaching") return "current";
  return page.week.next ? "next" : "all";
}

export function sessionsOf(
  sessions: readonly PublicSession[],
  day: Day,
  letter: Week | null,
): PublicSession[] {
  return sessions.filter(
    (s) => s.day === day && (letter === null || s.week === null || s.week === letter),
  );
}

const WEEKDAYS: Day[] = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];

/** The day to open on: today if classes run that day this week, else the first day. */
export function defaultDay(page: PublicTimetable, shown: Shown): Day {
  const first = page.days[0] ?? "MON";
  if (shown !== "current" || page.week === null) return first;
  const today = WEEKDAYS[new Date(`${page.week.today}T12:00:00`).getDay()];
  return today && page.days.includes(today) ? today : first;
}
