/** Deep-merges `override` onto `base`: a key missing from a translation falls back to French. */
export type Messages = { [key: string]: string | Messages };

export function mergeMessages(base: Messages, override: Messages): Messages {
  const result: Messages = { ...base };
  for (const [key, value] of Object.entries(override)) {
    const current = result[key];
    result[key] =
      typeof value === "object" && typeof current === "object"
        ? mergeMessages(current, value)
        : value;
  }
  return result;
}
