/**
 * Tile colours (docs/design.md, "Carreaux"). A subject's colour is stored by the API
 * (`GET .../subject-colours`, never in the Instance): given when the subject is created,
 * then changed only by the user. `completeColours` gives one to a subject without a stored
 * colour, with the same rule as the server and the exports (backend/app/export/tiles.py),
 * checked on both sides with the vectors of data/tile-vectors.json.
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

export type StoredColours = Readonly<Record<string, TileName>>;

/**
 * The first colour of the palette no subject uses; when all ten are taken, the least used
 * one (the first in palette order among equals).
 */
function nextColour(used: ReadonlyMap<TileName, number>): TileName {
  let best: TileName = TILE_NAMES[0];
  for (const name of TILE_NAMES) {
    if ((used.get(name) ?? 0) < (used.get(best) ?? 0)) best = name;
  }
  return best;
}

/**
 * A colour for each subject: its stored colour, else the next colour given the colours
 * already held, subjects taken in the given order. Only the given subjects count as users of
 * a colour (a deleted subject frees its own).
 */
export function completeColours(
  subjectIds: Iterable<string>,
  stored: StoredColours | undefined,
): Map<string, TileName> {
  const ids = [...new Set(subjectIds)];
  const colours = new Map<string, TileName>();
  const used = new Map<TileName, number>();
  const hold = (id: string, colour: TileName) => {
    colours.set(id, colour);
    used.set(colour, (used.get(colour) ?? 0) + 1);
  };
  for (const id of ids) {
    const colour = stored?.[id];
    if (colour !== undefined && isTileName(colour)) hold(id, colour);
  }
  for (const id of ids) if (!colours.has(id)) hold(id, nextColour(used));
  return new Map(ids.map((id) => [id, colours.get(id)!]));
}

export function isTileName(value: string): value is TileName {
  return (TILE_NAMES as readonly string[]).includes(value);
}

/** Background and ink as CSS variables (from the @theme tokens). */
export function tileStyle(name: TileName): { background: string; color: string } {
  return { background: `var(--color-tile-${name})`, color: `var(--color-tile-${name}-ink)` };
}
