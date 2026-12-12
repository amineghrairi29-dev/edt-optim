/**
 * Tile colours (docs/design.md, "Carreaux"), assigned per establishment: the first ten
 * subjects (sorted by id) get ten different colours, the others the colour of their id's
 * hash. Same function in Python for the PDF and Excel exports (backend/app/export/tiles.py),
 * checked on both sides with the vectors of data/tile-vectors.json. A manual choice will be
 * stored later by the UI side, never in the Instance.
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

function hashedTile(subjectId: string): TileName {
  return TILE_NAMES[hashId(subjectId) % TILE_NAMES.length] ?? "cobalt";
}

/**
 * A tile for each subject: sorted by id (default sort, UTF-16 code units), the n-th of the
 * first ten gets the n-th colour, so ten subjects never share one; beyond ten, the hash.
 */
export function assignTiles(subjectIds: Iterable<string>): Map<string, TileName> {
  const ordered = [...new Set(subjectIds)].sort();
  return new Map(
    ordered.map((id, i) => [id, i < TILE_NAMES.length ? TILE_NAMES[i]! : hashedTile(id)]),
  );
}

/** The tile of one subject among the establishment's (an unknown id: its hash). */
export function tileIn(tiles: ReadonlyMap<string, TileName>, subjectId: string): TileName {
  return tiles.get(subjectId) ?? hashedTile(subjectId);
}

/** Background and ink as CSS variables (from the @theme tokens). */
export function tileStyle(name: TileName): { background: string; color: string } {
  return { background: `var(--color-tile-${name})`, color: `var(--color-tile-${name}-ink)` };
}
