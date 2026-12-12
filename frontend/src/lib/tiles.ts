/**
 * Tile colours (docs/design.md, "Carreaux"). A subject gets a stable colour from a hash of
 * its id. A manual choice will be stored later by the UI side, never in the Instance.
 */
export const TILE_NAMES = [
  "cobalt",
  "terracotta",
  "sky",
  "saffron",
  "turquoise",
  "mauve",
  "rose",
  "olive",
  "sand",
  "slate",
] as const;
export type TileName = (typeof TILE_NAMES)[number];

/** FNV-1a 32-bit: small, stable across sessions and machines. */
export function hashId(id: string): number {
  let hash = 0x811c9dc5;
  for (let i = 0; i < id.length; i += 1) {
    hash ^= id.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return hash >>> 0;
}

export function tileOf(subjectId: string): TileName {
  return TILE_NAMES[hashId(subjectId) % TILE_NAMES.length] ?? "cobalt";
}

/** Background and ink as CSS variables (from the @theme tokens). */
export function tileStyle(name: TileName): { background: string; color: string } {
  return { background: `var(--color-tile-${name})`, color: `var(--color-tile-${name}-ink)` };
}
