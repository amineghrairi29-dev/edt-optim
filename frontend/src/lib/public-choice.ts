/**
 * The group (and subgroup) a visitor chose on a public page, kept on the device. Storage
 * may be missing or refuse writes (private browsing, quotas): the page then simply asks
 * again; nothing throws.
 */
import type { PublicGroup } from "@/api/client";

export type Choice = { group: string; subgroup: string | null };

const key = (token: string) => `edt-optim.public.${token}`;

export function loadChoice(token: string): Choice | null {
  try {
    const raw = window.localStorage.getItem(key(token));
    if (!raw) return null;
    const value: unknown = JSON.parse(raw);
    if (
      typeof value === "object" &&
      value !== null &&
      typeof (value as Choice).group === "string" &&
      ((value as Choice).subgroup === null || typeof (value as Choice).subgroup === "string")
    ) {
      return { group: (value as Choice).group, subgroup: (value as Choice).subgroup };
    }
  } catch {
    // Unreadable storage or value: ask again.
  }
  return null;
}

export function saveChoice(token: string, choice: Choice | null) {
  try {
    if (choice === null) window.localStorage.removeItem(key(token));
    else window.localStorage.setItem(key(token), JSON.stringify(choice));
  } catch {
    // Private browsing or a full storage: the choice lasts for this visit only.
  }
}

/**
 * The choice to start from: the group of the QR code (`?g=`) first, then the stored one;
 * only if the published timetable still has that group (and subgroup).
 */
export function initialChoice(
  groups: readonly PublicGroup[],
  fromLink: string | null,
  stored: Choice | null,
): Choice | null {
  const find = (id: string) => groups.find((g) => g.id === id);
  if (fromLink && find(fromLink)) {
    const subgroup = stored?.group === fromLink && stored.subgroup ? stored.subgroup : null;
    return { group: fromLink, subgroup: validSubgroup(find(fromLink), subgroup) };
  }
  if (stored && find(stored.group)) {
    return { group: stored.group, subgroup: validSubgroup(find(stored.group), stored.subgroup) };
  }
  return null;
}

function validSubgroup(group: PublicGroup | undefined, subgroup: string | null): string | null {
  return subgroup && group?.subgroups.some((s) => s.id === subgroup) ? subgroup : null;
}
