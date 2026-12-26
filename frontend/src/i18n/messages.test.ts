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

/** `{` that opens an argument, not a plural branch (`one {…}`, `=0 {Done}`). */
const BRACE = /(?<!(?:=\d+|\b(?:zero|one|two|few|many|other)\b)\s*)\{(\w+)\s*[,}]/g;

/** ICU arguments of a message: `{name}`, `{name, plural, …}` (plural branches excluded). */
function argumentsOf(message: string): string[] {
  return [...new Set([...message.matchAll(BRACE)].map((m) => m[1] ?? ""))].sort();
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

  it("counts agree with their noun: « 1 jour », not « 1 jours »", () => {
    const tf = createTranslator({ locale: intlLocaleOf("fr"), messages: fr });
    const days = (available: number) =>
      tf("diagnosis.causes.too_few_slots", { id: "Maths · G1", needed: 2, available });
    expect(days(0)).toContain("n'a aucun jour possible");
    expect(days(1)).toContain("n'a qu'un jour possible");
    expect(days(3)).toContain("n'a que 3 jours possibles");
    expect(tf("diagnosis.causes.teacher_overload", { id: "X", needed: 1.5, available: 1 })).toBe(
      "L'enseignant X doit assurer 1,5 créneau par semaine pour 1 créneau libre.",
    );
    expect(tf("scenarios.kinds.add_room", { name: "S9", capacity: 1 })).toBe(
      "Ajouter la salle S9 (1 place)",
    );

    const ta = createTranslator({ locale: intlLocaleOf("ar"), messages: ar });
    const sessions = (needed: number) =>
      ta("diagnosis.causes.teacher_overload", { id: "X", needed, available: 0 });
    expect(sessions(1)).toContain("تأمين حصة واحدة");
    expect(sessions(2)).toContain("تأمين حصتين");
    expect(sessions(3)).toContain("تأمين 3 حصص");
    expect(sessions(11)).toContain("تأمين 11 حصةً");
    const arDays = (available: number) =>
      ta("diagnosis.causes.too_few_slots", { id: "X", needed: 2, available });
    expect(arDays(0)).toContain("وليس له أي يوم ممكن");
    expect(arDays(1)).toContain("وليس له إلا يوم واحد ممكن");
    expect(arDays(2)).toContain("وليس له إلا يومان ممكنان");
  });

  it("no French count stands bare before a plural noun", () => {
    // « {n} jours » reads « 1 jours »: such a count needs {n, plural, ...}.
    const bare = /\{\w+\} \p{Ll}+s\b/u;
    expect(paths(fr).filter((p) => bare.test(lookup(fr, p)))).toEqual([]);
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
