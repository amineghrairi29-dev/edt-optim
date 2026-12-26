import type { EntityKind } from "@/api/endpoints";

export const ENTITY_OF_KIND: Record<EntityKind, string> = {
  teachers: "teacher",
  rooms: "room",
  sections: "section",
  groups: "group",
  subgroups: "subgroup",
  subjects: "subject",
  lessons: "lesson",
};

const KIND_OF_ENTITY: Record<string, EntityKind> = {
  teacher: "teachers",
  room: "rooms",
  section: "sections",
  group: "groups",
  subgroup: "subgroups",
  subject: "subjects",
  lesson: "lessons",
};

export const routes = {
  home: () => "/",
  establishment: (e: string) => `/e/${e}`,
  entities: (e: string, kind: EntityKind) => `/e/${e}/${kind}`,
  settings: (e: string) => `/e/${e}/settings`,
  members: (e: string) => `/e/${e}/members`,
  dashboard: (e: string) => `/e/${e}/dashboard`,
  scenarios: (e: string) => `/e/${e}/scenarios`,
  versions: (e: string) => `/e/${e}/versions`,
  version: (e: string, v: string) => `/e/${e}/versions/${v}`,
  versionChanges: (e: string, v: string) => `/e/${e}/versions/${v}/changes`,
  login: () => "/login",
  password: () => "/account/password",
};

/**
 * Where an error of `validate` is fixed: the row of its entity (highlighted), or the
 * settings for the grid and the weights.
 */
export function hrefOfError(e: string, entity: string | null | undefined, id?: string | null) {
  const kind = entity ? KIND_OF_ENTITY[entity] : undefined;
  if (kind === undefined) return routes.settings(e);
  const base = routes.entities(e, kind);
  return id ? `${base}?highlight=${encodeURIComponent(id)}` : base;
}
