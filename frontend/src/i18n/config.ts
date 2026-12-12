export const locales = ["fr", "ar"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "fr";
export const LOCALE_COOKIE = "NEXT_LOCALE";

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (locales as readonly string[]).includes(value);
}

/**
 * Locales given to next-intl (and so to Intl): Arabic keeps Western digits (0-9) whatever
 * the browser's ICU, where plain "ar" may give Arabic-Indic digits.
 */
const INTL_LOCALES = { fr: "fr", ar: "ar-u-nu-latn" } as const satisfies Record<Locale, string>;
export type IntlLocale = (typeof INTL_LOCALES)[Locale];

export function intlLocaleOf(locale: Locale): IntlLocale {
  return INTL_LOCALES[locale];
}

/** The app locale behind a next-intl locale (`useLocale()`, `getLocale()`). */
export function localeOf(intlLocale: string): Locale {
  const language = new Intl.Locale(intlLocale).language;
  return isLocale(language) ? language : defaultLocale;
}

export function directionOf(locale: Locale): "ltr" | "rtl" {
  return locale === "ar" ? "rtl" : "ltr";
}
