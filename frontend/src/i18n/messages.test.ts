import { createTranslator } from "next-intl";
import { describe, expect, it } from "vitest";

import ar from "../../messages/ar.json";
import fr from "../../messages/fr.json";
import { directionOf, intlLocaleOf, localeOf, locales } from "./config";
import { mergeMessages, type Messages } from "./merge";

function paths(messages: Messages, prefix = ""): string[] {
  return Object.entries(messages).flatMap(([key, value]) =>
    typeof value === "string" ? [`${prefix}${key}`] : paths(value, `${prefix}${key}.`),
  );
}

function lookup(messages: Messages, path: string): string {
  let node: string | Messages | undefined = messages;
  for (const key of path.split(".")) node = typeof node === "object" ? node[key] : undefined;
  if (typeof node !== "string") throw new Error(`${path}: not a message`);
  return node;
}

/** ICU arguments of a message: `{name}`, `{name, plural, …}` (plural branches excluded). */
function argumentsOf(message: string): string[] {
  return [...new Set([...message.matchAll(/\{(\w+)\s*[,}]/g)].map((m) => m[1] ?? ""))].sort();
}

describe("messages", () => {
  it("Arabic translates every French key", () => {
    const translated = new Set(paths(ar));
    expect(paths(fr).filter((p) => !translated.has(p))).toEqual([]);
  });

  it("Arabic only translates keys that exist in French", () => {
    const known = new Set(paths(fr));
    expect(paths(ar).filter((p) => !known.has(p))).toEqual([]);
  });

  it("Arabic messages take the same arguments as French ones", () => {
    const mismatched = paths(fr).filter(
      (p) => argumentsOf(lookup(fr, p)).join() !== argumentsOf(lookup(ar, p)).join(),
    );
    expect(mismatched).toEqual([]);
  });

  it("never says solver: the interface speaks of generation", () => {
    const solver = /solveur|solver|مُحلِّل|محلل/i;
    const offending = [
      ...paths(fr).filter((p) => solver.test(lookup(fr, p))),
      ...paths(ar).filter((p) => solver.test(lookup(ar, p))),
    ];
    expect(offending).toEqual([]);
  });

  it("a key missing in a translation falls back to French", () => {
    const merged = mergeMessages(fr, { nav: { teachers: "X" } }) as typeof fr;
    expect(merged.nav.teachers).toBe("X");
    expect(merged.nav.rooms).toBe(fr.nav.rooms);
  });

  it("Arabic plurals use Arabic forms and Western digits", () => {
    const t = createTranslator({ locale: intlLocaleOf("ar"), messages: ar });
    const invalid = (count: number) => t("validate.invalid", { count });
    expect(invalid(1)).toBe("مشكلة واحدة يجب إصلاحها");
    expect(invalid(2)).toBe("مشكلتان يجب إصلاحهما");
    expect(invalid(3)).toBe("3 مشاكل يجب إصلاحها");
    expect(invalid(12)).toBe("12 مشكلةً يجب إصلاحها");
    expect(invalid(100)).toBe("100 مشكلة يجب إصلاحها");
    expect(t("entities.count", { count: 0 })).toBe("لا يوجد أي سطر");
  });

  it("the Intl locale maps back to the app locale", () => {
    expect(intlLocaleOf("ar")).toBe("ar-u-nu-latn");
    for (const locale of locales) expect(localeOf(intlLocaleOf(locale))).toBe(locale);
    expect(localeOf("en-US")).toBe("fr");
  });

  it("Arabic is right-to-left", () => {
    expect(directionOf("ar")).toBe("rtl");
    expect(directionOf("fr")).toBe("ltr");
  });
});
