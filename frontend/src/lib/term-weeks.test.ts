import { describe, expect, it } from "vitest";

import { addWeek, mondayOf } from "./term-weeks";

describe("holiday weeks", () => {
  it("any day names its week, kept as its Monday", () => {
    expect(mondayOf("2026-10-26")).toBe("2026-10-26"); // a Monday
    expect(mondayOf("2026-10-29")).toBe("2026-10-26");
    expect(mondayOf("2026-11-01")).toBe("2026-10-26"); // Sunday: the week before
    expect(mondayOf("2027-01-01")).toBe("2026-12-28"); // across a year
  });

  it("are kept once each, in order", () => {
    expect(addWeek(["2026-12-21"], "2026-10-28")).toEqual(["2026-10-26", "2026-12-21"]);
    expect(addWeek(["2026-10-26"], "2026-10-30")).toEqual(["2026-10-26"]);
  });
});
