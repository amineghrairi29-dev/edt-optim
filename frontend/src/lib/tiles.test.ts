import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

import { completeColours, TILE_NAMES, type StoredColours, type TileName } from "./tiles";

const css = readFileSync(resolve("src/app/globals.css"), "utf8");
/** Shared with backend/tests/test_export.py: screen, PDF and Excel give the same colours. */
const vectors = JSON.parse(readFileSync(resolve("../data/tile-vectors.json"), "utf8")) as {
  complete: {
    name: string;
    subjects: string[];
    stored: StoredColours;
    colours: Record<string, TileName>;
  }[];
};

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
  it.each(vectors.complete)("completion matches the shared vectors: $name", (vector) => {
    const colours = completeColours(vector.subjects, vector.stored);
    expect([...colours.keys()]).toEqual(vector.subjects);
    expect(Object.fromEntries(colours)).toEqual(vector.colours);
  });

  it.each(Array.from({ length: 10 }, (_, i) => i + 1))(
    "%i subjects never share a colour",
    (count) => {
      const ids = Array.from({ length: count }, (_, i) => `X${i}`);
      expect(new Set(completeColours(ids, {}).values()).size).toBe(count);
    },
  );

  it("adding a subject never changes the colour of the others", () => {
    let stored: Record<string, TileName> = {};
    const ids: string[] = [];
    for (let i = 0; i < 25; i += 1) {
      ids.push(String((i * 7) % 25).padStart(2, "0"));
      const colours = Object.fromEntries(completeColours(ids, stored));
      for (const [id, colour] of Object.entries(stored)) expect(colours[id]).toBe(colour);
      stored = colours;
    }
  });

  it("ignores an unknown stored value and works before the colours are loaded", () => {
    const stored = { A: "fuchsia" } as unknown as StoredColours;
    expect(Object.fromEntries(completeColours(["A", "B"], stored))).toEqual({
      A: "cobalt",
      B: "terracotta",
    });
    expect(completeColours(["A"], undefined).get("A")).toBe("cobalt");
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
    expect(contrast(token("z-primary-ink"), token("z-primary"))).toBeGreaterThanOrEqual(4.5);
  });
});
