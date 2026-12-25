import { describe, expect, it } from "vitest";

import { page } from "@/test/public-fixtures";

import { defaultDay, defaultShown, letterOf, sessionsOf } from "./public-week";

describe("the week a public page shows", () => {
  it("this week while classes run, its letter or the next week's", () => {
    const p = page();
    expect(defaultShown(p)).toBe("current");
    expect(letterOf(p, "current")).toBe("A");
    expect(letterOf(p, "next")).toBe("B");
    expect(letterOf(p, "all")).toBeNull();
  });

  it("during holidays, the week classes resume", () => {
    const p = page({
      week: {
        today: "2026-10-28",
        phase: "holiday",
        current: null,
        next: { number: 7, week: "A", monday: "2026-11-02" },
      },
    });
    expect(defaultShown(p)).toBe("next");
    expect(letterOf(p, "next")).toBe("A");
  });

  it("everything when the term has no dates or is over", () => {
    expect(defaultShown(page({ week: null }))).toBe("all");
    expect(
      defaultShown(
        page({ week: { today: "2027-01-10", phase: "after", current: null, next: null } }),
      ),
    ).toBe("all");
  });

  it("keeps weekly sessions and those of the week's letter", () => {
    const p = page();
    expect(sessionsOf(p.sessions, "TUE", "A").map((s) => s.subject)).toEqual(["Physique"]);
    expect(sessionsOf(p.sessions, "TUE", "B").map((s) => s.subject)).toEqual(["Chimie"]);
    expect(sessionsOf(p.sessions, "TUE", null)).toHaveLength(2);
    expect(sessionsOf(p.sessions, "MON", "B").map((s) => s.subject)).toEqual(["Maths"]);
  });

  it("opens on today when it has classes this week", () => {
    expect(defaultDay(page(), "current")).toBe("TUE");
    expect(defaultDay(page(), "next")).toBe("MON");
    const sunday = page({
      week: { ...page().week!, today: "2026-10-18" },
    });
    expect(defaultDay(sunday, "current")).toBe("MON");
  });
});
