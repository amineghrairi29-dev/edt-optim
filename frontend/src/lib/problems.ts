import type { ErrorItem } from "@/api/client";

/**
 * Codes without a `loc` that still name one field of the form (consistency issues of the
 * solver models, and the API's duplicate-id / in-use checks).
 */
const FIELD_OF_CODE: Record<string, string> = {
  duplicate_id: "id",
  unknown_group: "group_id",
  unknown_subject: "subject_id",
  unknown_teacher: "teacher_id",
  duration_exceeds_block: "duration",
  volume_no_rhythm: "volume_h",
  avoid_unavailable_overlap: "avoid",
  slot_outside_grid: "unavailable",
};

export interface FieldErrors {
  /** Items attached to a field of the form, by field name. */
  fields: Record<string, ErrorItem[]>;
  /** Items no field of the form can show (shown above the form). */
  rest: ErrorItem[];
}

/**
 * Places each error item of a problem on a field of the form.
 *
 * `loc` comes from Pydantic, without "body": ["capacity"], ["unavailable", 0, "period"] for
 * an entity, ["periods", 1, "end"] for the grid. Its first part that names a field wins;
 * otherwise the code decides (FIELD_OF_CODE); otherwise the item is "rest".
 */
export function problemToFieldErrors(
  items: readonly ErrorItem[],
  fieldNames: readonly string[],
  aliases: Record<string, string> = {},
): FieldErrors {
  const known = new Set(fieldNames);
  const result: FieldErrors = { fields: {}, rest: [] };
  for (const item of items) {
    const field = fieldOf(item, known, aliases);
    if (field === undefined) result.rest.push(item);
    else (result.fields[field] ??= []).push(item);
  }
  return result;
}

function fieldOf(
  item: ErrorItem,
  known: Set<string>,
  aliases: Record<string, string>,
): string | undefined {
  const resolve = (name: string) => {
    const target = aliases[name] ?? name;
    return known.has(target) ? target : undefined;
  };
  for (const part of item.loc ?? []) {
    if (typeof part !== "string") continue;
    const field = resolve(part);
    if (field !== undefined) return field;
  }
  const byCode = FIELD_OF_CODE[item.code];
  return byCode === undefined ? undefined : resolve(byCode);
}

/** Index of the list item an error points at: ["periods", 1, "end"] -> 1 for "periods". */
export function rowIndexOf(item: ErrorItem, list: string): number | undefined {
  const loc = item.loc ?? [];
  const at = loc.indexOf(list);
  const next = at >= 0 ? loc[at + 1] : undefined;
  return typeof next === "number" ? next : undefined;
}
