/** A published timetable as the public pages get it (see backend tests/api/test_public.py). */
import type { PublicIndex, PublicSession, PublicTimetable } from "@/api/client";

export const TOKEN = "tok";

export const INDEX: PublicIndex = {
  establishment: "Centre",
  term: {
    label: "2026-2027 S1",
    starts_on: "2026-09-14",
    ends_on: "2026-12-18",
    holiday_weeks: ["2026-10-26"],
  },
  groups: [
    {
      id: "G1",
      name: "Groupe 1",
      subgroups: [
        { id: "G1a", name: "G1 A" },
        { id: "G1b", name: "G1 B" },
      ],
    },
    { id: "G2", name: "Groupe 2", subgroups: [] },
  ],
  branding: {
    custom: false,
    day: {
      primary: { color: "#E2582B", ink: "#FFFFFF" },
      secondary: { color: "#E2582B", ink: "#FFFFFF" },
      accent: { color: "#E2582B", ink: "#FFFFFF" },
    },
    font_heading: "reem-kufi-kufam",
    font_text: "inter-cairo",
    logo: null,
  },
};

const session = (overrides: Partial<PublicSession>): PublicSession => ({
  day: "MON",
  start_period: 0,
  duration: 1,
  week: null,
  subject: "Maths",
  kind: "C",
  room: "Salle R1",
  teacher: "Enseignant T1",
  audience: "Section S",
  colour: "cobalt",
  ...overrides,
});

export function page(overrides: Partial<PublicTimetable> = {}): PublicTimetable {
  return {
    establishment: "Centre",
    term: INDEX.term,
    published_at: "2026-10-12T09:00:00Z",
    group: INDEX.groups[0]!,
    subgroup: { id: "G1a", name: "G1 A" },
    days: ["MON", "TUE", "WED"],
    periods: [
      { start: "08:30:00", end: "10:00:00" },
      { start: "10:15:00", end: "11:45:00" },
    ],
    sessions: [
      session({}),
      session({
        day: "TUE",
        subject: "Physique",
        kind: "TP",
        week: "A",
        room: "Salle R2",
        teacher: "Enseignant T2",
        audience: "G1 A",
        colour: "turquoise",
      }),
      session({
        day: "TUE",
        start_period: 1,
        subject: "Chimie",
        kind: "TP",
        week: "B",
        room: "Labo",
        teacher: "Enseignant T3",
        audience: "G1 A",
        colour: null,
      }),
    ],
    // Tuesday 13 October 2026: teaching week 5 (A); the next one, B.
    week: {
      today: "2026-10-13",
      phase: "teaching",
      current: { number: 5, week: "A", monday: "2026-10-12" },
      next: { number: 6, week: "B", monday: "2026-10-19" },
    },
    changes: {
      published_at: "2026-10-12T09:00:00Z",
      items: [
        {
          kind: "changed",
          subject: "Physique",
          moved: true,
          room_changed: false,
          teacher_changed: false,
          before: {
            day: "MON",
            start_period: 1,
            duration: 1,
            week: "A",
            room: "Salle R2",
            teacher: "Enseignant T2",
          },
          after: {
            day: "TUE",
            start_period: 0,
            duration: 1,
            week: "A",
            room: "Salle R2",
            teacher: "Enseignant T2",
          },
        },
      ],
    },
    calendar: true,
    ...overrides,
  };
}
