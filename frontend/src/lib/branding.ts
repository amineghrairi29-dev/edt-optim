import type { Schemas } from "@/api/client";

export type FontKey = Schemas["FontKey"];
export type ThemeTokens = Schemas["ThemeTokens"];

/**
 * CSS stack of each font pair of the catalogue (backend app/branding/fonts.py): the Latin
 * family, then the Arabic one. Each Arabic file carries a unicode-range (app/fonts.ts), so a
 * Latin letter never falls on the Arabic font, whatever the order.
 */
export const FONT_STACKS: Record<FontKey, string> = {
  "inter-cairo": "var(--font-inter), var(--font-cairo), ui-sans-serif, system-ui, sans-serif",
  "reem-kufi-kufam":
    "var(--font-kufam), var(--font-reem-kufi), var(--font-inter), ui-sans-serif, sans-serif",
  "poppins-tajawal":
    "var(--font-poppins), var(--font-tajawal), ui-sans-serif, system-ui, sans-serif",
  "montserrat-alexandria":
    "var(--font-montserrat), var(--font-alexandria), ui-sans-serif, system-ui, sans-serif",
};

const HEX = /^#[0-9a-f]{6}$/i;

export type Charter = {
  /** Tokens of the night theme (admin screens), if the charter changes them. */
  night?: ThemeTokens;
  /** Tokens of the day theme (public pages). */
  day?: ThemeTokens;
  fontText: FontKey;
  fontHeading: FontKey;
};

function declarations(tokens: ThemeTokens): string[] {
  const out: string[] = [];
  const roles = [
    ["primary", tokens.primary],
    ["secondary", tokens.secondary],
    ["highlight", tokens.accent],
  ] as const;
  for (const [name, swatch] of roles) {
    // Checked here too: this string goes into a <style> element as is.
    if (HEX.test(swatch.color) && HEX.test(swatch.ink)) {
      out.push(`--z-${name}:${swatch.color}`, `--z-${name}-ink:${swatch.ink}`);
    }
  }
  return out;
}

/**
 * The overrides of an establishment's charter, as CSS for a <style> rendered by the server.
 * `html:root` and `html [data-theme="day"]` outrank the defaults of globals.css whatever
 * the order; the day theme may cover a subtree only (public pages).
 */
export function charterCss({ night, day, fontText, fontHeading }: Charter): string {
  const root: string[] = night ? declarations(night) : [];
  const text = FONT_STACKS[fontText];
  const heading = FONT_STACKS[fontHeading];
  if (text) root.push(`--brand-font-text:${text}`);
  if (heading) root.push(`--brand-font-heading:${heading}`);
  const rules: string[] = [];
  if (root.length) rules.push(`html:root{${root.join(";")}}`);
  const dayRules = day ? declarations(day) : [];
  if (dayRules.length) rules.push(`html [data-theme="day"]{${dayRules.join(";")}}`);
  return rules.join("\n");
}

/** URL of a logo, through the Next.js proxy; its hash makes a new logo a new URL. */
export function logoUrl(path: string, sha256: string): string {
  return `/api${path}?v=${encodeURIComponent(sha256.slice(0, 16))}`;
}
