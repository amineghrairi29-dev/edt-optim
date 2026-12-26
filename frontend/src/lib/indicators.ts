/** Indicators of a timetable (solver.metrics.INDICATORS), in the order they are shown. */
export const INDICATORS = [
  "score",
  "student_gaps",
  "teacher_gaps",
  "teacher_days",
  "student_days",
  "late",
  "saturday",
  "room_occupancy",
] as const;

export type Indicator = (typeof INDICATORS)[number];

export function isIndicator(name: string): name is Indicator {
  return (INDICATORS as readonly string[]).includes(name);
}
