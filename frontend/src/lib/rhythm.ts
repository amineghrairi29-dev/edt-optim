/**
 * Rhythms of a lesson: weekly sessions and fortnightly ones ("Q", held on week A or week B),
 * written as in the Excel import: 2, Q, 1+Q, 2Q. A lesson given as a semester volume gets
 * its rhythm from the establishment's rhythm table, as the solver does.
 */
import type { Rhythm, SemesterSettings } from "@/api/client";

export type Sessions = { weekly: number; fortnightly: number };

/** The built-in table (solver `DEFAULT_RHYTHMS`; a test checks it against the API schema).
 * 7, 14, 21 and 42 h come from the analysed timetables; 10.5, 31.5 and 63 h are computed. */
export const DEFAULT_RHYTHMS: readonly Rhythm[] = [
  { volume_h: 7, sessions_per_week: 0, fortnightly_sessions: 1, to_confirm: false },
  { volume_h: 10.5, sessions_per_week: 0, fortnightly_sessions: 1, to_confirm: true },
  { volume_h: 14, sessions_per_week: 0, fortnightly_sessions: 1, to_confirm: false },
  { volume_h: 21, sessions_per_week: 1, fortnightly_sessions: 0, to_confirm: false },
  { volume_h: 31.5, sessions_per_week: 1, fortnightly_sessions: 1, to_confirm: true },
  { volume_h: 42, sessions_per_week: 2, fortnightly_sessions: 0, to_confirm: false },
  { volume_h: 63, sessions_per_week: 3, fortnightly_sessions: 0, to_confirm: true },
];

const PATTERN = /^(?:(?:(\d+)\+)?(\d*)Q|(\d+))$/;

/** "1+Q" -> { weekly: 1, fortnightly: 1 }; null when the text is not a rhythm. */
export function parseRhythm(text: string): Sessions | null {
  const match = PATTERN.exec(text.replace(/\s+/g, "").toUpperCase());
  if (!match) return null;
  const [, weekly, fortnightly, alone] = match;
  if (alone !== undefined) return { weekly: Number(alone), fortnightly: 0 };
  return { weekly: Number(weekly ?? 0), fortnightly: fortnightly ? Number(fortnightly) : 1 };
}

/** { weekly: 1, fortnightly: 1 } -> "1+Q"; a plain number without fortnightly sessions. */
export function formatRhythm({ weekly, fortnightly }: Sessions): string {
  if (!fortnightly) return String(weekly);
  const q = fortnightly === 1 ? "Q" : `${fortnightly}Q`;
  return weekly ? `${weekly}+${q}` : q;
}

export const sessionsOf = (r: Pick<Rhythm, "sessions_per_week" | "fortnightly_sessions">) => ({
  weekly: r.sessions_per_week,
  fortnightly: r.fortnightly_sessions ?? 0,
});

/** The line of the table converting `volume` hours in sessions of `duration` periods (the
 * table is written for one-period sessions: a two-period session counts double). */
export function rhythmFor(
  semester: Pick<SemesterSettings, "rhythms"> | undefined,
  volume: number,
  duration: number,
): Rhythm | null {
  const key = Math.round((volume / duration) * 1e6) / 1e6;
  return (semester?.rhythms ?? []).find((r) => Math.round(r.volume_h * 1e6) / 1e6 === key) ?? null;
}

/** "10.5" or "10,5" -> 10.5; NaN when not a number. */
export const parseHours = (text: string) => Number(text.trim().replace(",", "."));

/** 10.5 -> "10,5" in French and Arabic (the interface's decimal comma). */
export const formatHours = (hours: number) => String(hours).replace(".", ",");

/** A score of a two-week cycle shown per week, with one decimal if needed. */
export function perWeek(total: number, weeks: number | undefined): string {
  const value = total / (weeks && weeks > 1 ? weeks : 1);
  return Number.isInteger(value) ? String(value) : value.toFixed(1).replace(".", ",");
}
