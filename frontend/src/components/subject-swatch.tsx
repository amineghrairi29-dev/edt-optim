import { tileOf, tileStyle } from "@/lib/tiles";

/** Pill of the subject's tile colour, then its name (colour never carries meaning alone). */
export function SubjectSwatch({ id, name }: { id: string; name: string }) {
  const tile = tileOf(id);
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
