import { describe, expect, it } from "vitest";

import openapi from "../../openapi.json";

import {
  DEFAULT_RHYTHMS,
  formatHours,
  formatRhythm,
  parseHours,
  parseRhythm,
  perWeek,
  rhythmFor,
} from "./rhythm";

const TABLE = {
  rhythms: [
    { volume_h: 7, sessions_per_week: 0, fortnightly_sessions: 1, to_confirm: false },
    { volume_h: 21, sessions_per_week: 1, fortnightly_sessions: 0, to_confirm: false },
    { volume_h: 31.5, sessions_per_week: 1, fortnightly_sessions: 1, to_confirm: true },
  ],
};

describe("rhythms", () => {
  it.each([
    ["2", 2, 0],
    ["Q", 0, 1],
    ["q", 0, 1],
    ["1+Q", 1, 1],
    [" 1 + q ", 1, 1],
    ["2Q", 0, 2],
    ["1+2Q", 1, 2],
  ])("reads %s", (text, weekly, fortnightly) => {
    expect(parseRhythm(text)).toEqual({ weekly, fortnightly });
    expect(parseRhythm(formatRhythm({ weekly, fortnightly }))).toEqual({ weekly, fortnightly });
  });

  it.each(["", "deux", "1+", "Q+1", "+Q"])("refuses %j", (text) => {
    expect(parseRhythm(text)).toBeNull();
  });

  it("writes a plain number without fortnightly sessions", () => {
    expect(formatRhythm({ weekly: 2, fortnightly: 0 })).toBe("2");
    expect(formatRhythm({ weekly: 0, fortnightly: 1 })).toBe("Q");
  });

  it("finds the line of a volume, a long session counting double", () => {
    expect(rhythmFor(TABLE, 31.5, 1)?.fortnightly_sessions).toBe(1);
    expect(rhythmFor(TABLE, 42, 2)?.sessions_per_week).toBe(1);
    expect(rhythmFor(TABLE, 25, 1)).toBeNull();
    expect(rhythmFor(undefined, 21, 1)).toBeNull();
  });

  it("reads and writes hours with a decimal comma", () => {
    expect(parseHours("10,5")).toBe(10.5);
    expect(parseHours(" 42 ")).toBe(42);
    expect(Number.isNaN(parseHours("beaucoup"))).toBe(true);
    expect(formatHours(10.5)).toBe("10,5");
  });

  it("shows a two-week score per week", () => {
    expect(perWeek(40, 1)).toBe("40");
    expect(perWeek(40, undefined)).toBe("40");
    expect(perWeek(5158, 2)).toBe("2579");
    expect(perWeek(5159, 2)).toBe("2579,5");
  });

  it("knows the built-in table of the API", () => {
    expect(DEFAULT_RHYTHMS).toEqual(
      openapi.components.schemas.SemesterSettings.properties.rhythms.default,
    );
  });
});
