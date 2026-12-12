import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { hashId, TILE_NAMES, tileOf } from "./tiles";

const css = readFileSync(resolve("src/app/globals.css"), "utf8");

function token(name: string): string {
  const match = new RegExp(`--${name}:\\s*(#[0-9a-fA-F]{6})`).exec(css);
  if (!match?.[1]) throw new Error(`token ${name} not found`);
  return match[1];
}

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = channels.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

describe("tile colours", () => {
  it("are stable for an id and spread over the palette", () => {
    expect(tileOf("MATH")).toBe(tileOf("MATH"));
    expect(hashId("MATH")).toBe(hashId("MATH"));
    const used = new Set(Array.from({ length: 200 }, (_, i) => tileOf(`S${i}`)));
    expect(used.size).toBe(TILE_NAMES.length);
  });

  it.each(TILE_NAMES)("%s ink has a contrast of at least 4.5:1", (name) => {
    expect(
      contrast(token(`color-tile-${name}`), token(`color-tile-${name}-ink`)),
    ).toBeGreaterThanOrEqual(4.5);
  });
});

describe("night theme text", () => {
  it.each(["z-bg", "z-surface", "z-surface-2"])("text and text-muted on %s reach 4.5:1", (bg) => {
    expect(contrast(token("z-text"), token(bg))).toBeGreaterThanOrEqual(4.5);
    expect(contrast(token("z-text-muted"), token(bg))).toBeGreaterThanOrEqual(4.5);
  });

  it("accent ink on accent reaches 4.5:1", () => {
    expect(contrast(token("z-accent-ink"), token("z-accent"))).toBeGreaterThanOrEqual(4.5);
  });
});
