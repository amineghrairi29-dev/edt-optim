/** Holiday weeks of a term: any day names its week, kept as its Monday (ISO dates). */

export function mondayOf(iso: string): string {
  const day = new Date(`${iso}T00:00:00Z`);
  const back = (day.getUTCDay() + 6) % 7; // Monday: 0
  day.setUTCDate(day.getUTCDate() - back);
  return day.toISOString().slice(0, 10);
}

/** The weeks with one more (its Monday), once each, in order. */
export function addWeek(weeks: readonly string[], iso: string): string[] {
  return [...new Set([...weeks, mondayOf(iso)])].sort();
}
