import { tileStyle, type TileName } from "@/lib/tiles";

/**
 * Pill of the subject's tile colour, then its name (colour never carries meaning alone).
 * `tile` comes from `assignTiles` over all the establishment's subjects.
 */
export function SubjectSwatch({ tile, name }: { tile: TileName; name: string }) {
  return (
    <span className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        data-tile={tile}
        className="inline-block size-3 shrink-0 rounded-full"
        style={{ background: tileStyle(tile).background }}
      />
      <span>{name}</span>
    </span>
  );
}
