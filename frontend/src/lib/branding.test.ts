import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { charterCss, FONT_STACKS, logoUrl, type ThemeTokens } from "./branding";

const OCEAN_NIGHT: ThemeTokens = {
  primary: { color: "#4A9FEE", ink: "#111111" },
  secondary: { color: "#33AACF", ink: "#111111" },
  accent: { color: "#F09028", ink: "#111111" },
};
const OCEAN_DAY: ThemeTokens = {
  primary: { color: "#0069B4", ink: "#FFFFFF" },
  secondary: { color: "#007492", ink: "#FFFFFF" },
  accent: { color: "#9F5900", ink: "#FFFFFF" },
};

describe("charterCss", () => {
  it("overrides the three roles of each theme and the two fonts", () => {
    const css = charterCss({
      night: OCEAN_NIGHT,
      day: OCEAN_DAY,
      fontText: "montserrat-alexandria",
      fontHeading: "poppins-tajawal",
    });
    const [root, day] = css.split("\n");
    expect(root).toMatch(/^html:root\{/);
    expect(root).toContain("--z-primary:#4A9FEE;--z-primary-ink:#111111");
    expect(root).toContain("--z-secondary:#33AACF");
    expect(root).toContain("--z-highlight:#F09028");
    expect(root).toContain(`--brand-font-text:${FONT_STACKS["montserrat-alexandria"]}`);
    expect(root).toContain(`--brand-font-heading:${FONT_STACKS["poppins-tajawal"]}`);
    expect(day).toBe(
      'html [data-theme="day"]{--z-primary:#0069B4;--z-primary-ink:#FFFFFF;' +
        "--z-secondary:#007492;--z-secondary-ink:#FFFFFF;" +
        "--z-highlight:#9F5900;--z-highlight-ink:#FFFFFF}",
    );
  });

  it("leaves out a theme it is not given", () => {
    const css = charterCss({ day: OCEAN_DAY, fontText: "inter-cairo", fontHeading: "inter-cairo" });
    expect(css).not.toContain("--z-primary:#4A9FEE");
    expect(css).toContain('html [data-theme="day"]');
  });

  it("drops a colour that is not a hex code: nothing can leave the declaration", () => {
    const css = charterCss({
      day: { ...OCEAN_DAY, primary: { color: "red}body{display:none", ink: "#FFFFFF" } },
      fontText: "inter-cairo",
      fontHeading: "inter-cairo",
    });
    expect(css).not.toContain("display");
    expect(css).not.toContain("--z-primary:");
    expect(css).toContain("--z-secondary:#007492");
  });

  it("ignores a font key outside the catalogue", () => {
    const css = charterCss({
      fontText: "comic-sans" as never,
      fontHeading: "inter-cairo",
    });
    expect(css).not.toContain("--brand-font-text");
    expect(css).toContain("--brand-font-heading");
  });
});

describe("FONT_STACKS", () => {
  it("names only fonts declared in app/fonts.ts", () => {
    const fonts = readFileSync(join(__dirname, "../app/fonts.ts"), "utf8");
    const declared = new Set([...fonts.matchAll(/variable: "(--font-[a-z-]+)"/g)].map((m) => m[1]));
    for (const stack of Object.values(FONT_STACKS)) {
      for (const [, name] of stack.matchAll(/var\((--font-[a-z-]+)\)/g)) {
        expect(declared).toContain(name);
      }
    }
  });

  it("keeps the defaults of globals.css", () => {
    const css = readFileSync(join(__dirname, "../app/globals.css"), "utf8").replace(/\s+/g, " ");
    expect(css).toContain(`--brand-font-text: ${FONT_STACKS["inter-cairo"]};`);
    expect(css).toContain(`--brand-font-heading: ${FONT_STACKS["reem-kufi-kufam"]};`);
  });
});

it("logoUrl goes through the proxy and changes with the logo", () => {
  expect(logoUrl("/public/abc/logo", "0123456789abcdef0123")).toBe(
    "/api/public/abc/logo?v=0123456789abcdef",
  );
});
