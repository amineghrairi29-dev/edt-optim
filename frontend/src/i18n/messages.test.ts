import { describe, expect, it } from "vitest";

import ar from "../../messages/ar.json";
import fr from "../../messages/fr.json";
import { directionOf } from "./config";
import { mergeMessages, type Messages } from "./merge";

function paths(messages: Messages, prefix = ""): string[] {
  return Object.entries(messages).flatMap(([key, value]) =>
    typeof value === "string" ? [`${prefix}${key}`] : paths(value, `${prefix}${key}.`),
  );
}

describe("messages", () => {
  it("Arabic only translates keys that exist in French", () => {
    const known = new Set(paths(fr));
    expect(paths(ar).filter((p) => !known.has(p))).toEqual([]);
  });

  it("a key missing in Arabic falls back to French", () => {
    const merged = mergeMessages(fr, ar) as typeof fr;
    expect(merged.nav.teachers).toBe(ar.nav.teachers);
    expect(merged.common.save).toBe(fr.common.save);
  });

  it("Arabic is right-to-left", () => {
    expect(directionOf("ar")).toBe("rtl");
    expect(directionOf("fr")).toBe("ltr");
  });
});
