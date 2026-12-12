/** Every call of the screens of step 7a, typed by the generated OpenAPI schema. */
import { api, unwrap, type Schemas } from "./client";

const E = "/establishments/{establishment_id}" as const;
const at = (establishment_id: string) => ({ params: { path: { establishment_id } } });

export const establishments = {
  list: () => unwrap(api.GET("/establishments")),
  get: (id: string) => unwrap(api.GET(E, at(id))),
  create: (body: Schemas["EstablishmentCreate"]) => unwrap(api.POST("/establishments", { body })),
  update: (id: string, body: Schemas["EstablishmentUpdate"]) =>
    unwrap(api.PATCH(E, { ...at(id), body })),
};

export const settings = {
  getGrid: (e: string) => unwrap(api.GET(`${E}/grid`, at(e))),
  putGrid: (e: string, body: Schemas["TimeGrid"]) =>
    unwrap(api.PUT(`${E}/grid`, { ...at(e), body })),
  getWeights: (e: string) => unwrap(api.GET(`${E}/weights`, at(e))),
  putWeights: (e: string, body: Schemas["Weights"]) =>
    unwrap(api.PUT(`${E}/weights`, { ...at(e), body })),
};

export const instance = {
  /** Without a document: validates the stored data. */
  validate: (e: string, body?: Record<string, unknown>) =>
    unwrap(api.POST(`${E}/validate`, { ...at(e), body: body ?? null })),
  export: (e: string) => unwrap(api.GET(`${E}/export`, at(e))),
  import: (e: string, body: Record<string, unknown>, replace: boolean) =>
    unwrap(
      api.POST(`${E}/import`, {
        params: { path: { establishment_id: e }, query: { replace } },
        body,
      }),
    ),
};

export const teachers = {
  list: (e: string) => unwrap(api.GET(`${E}/teachers`, at(e))),
  create: (e: string, body: Schemas["Teacher"]) =>
    unwrap(api.POST(`${E}/teachers`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["TeacherUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/teachers/{teacher_id}`, {
        params: { path: { establishment_id: e, teacher_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/teachers/{teacher_id}`, {
        params: { path: { establishment_id: e, teacher_id: id } },
      }),
    ),
};

export const rooms = {
  list: (e: string) => unwrap(api.GET(`${E}/rooms`, at(e))),
  create: (e: string, body: Schemas["Room"]) => unwrap(api.POST(`${E}/rooms`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["RoomUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/rooms/{room_id}`, {
        params: { path: { establishment_id: e, room_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/rooms/{room_id}`, {
        params: { path: { establishment_id: e, room_id: id } },
      }),
    ),
};

export const groups = {
  list: (e: string) => unwrap(api.GET(`${E}/groups`, at(e))),
  create: (e: string, body: Schemas["Group"]) =>
    unwrap(api.POST(`${E}/groups`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["GroupUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/groups/{group_id}`, {
        params: { path: { establishment_id: e, group_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/groups/{group_id}`, {
        params: { path: { establishment_id: e, group_id: id } },
      }),
    ),
};

export const subjects = {
  list: (e: string) => unwrap(api.GET(`${E}/subjects`, at(e))),
  create: (e: string, body: Schemas["Subject"]) =>
    unwrap(api.POST(`${E}/subjects`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["SubjectUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/subjects/{subject_id}`, {
        params: { path: { establishment_id: e, subject_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/subjects/{subject_id}`, {
        params: { path: { establishment_id: e, subject_id: id } },
      }),
    ),
};

export const lessons = {
  list: (e: string) => unwrap(api.GET(`${E}/lessons`, at(e))),
  create: (e: string, body: Schemas["Lesson"]) =>
    unwrap(api.POST(`${E}/lessons`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["LessonUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/lessons/{lesson_id}`, {
        params: { path: { establishment_id: e, lesson_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/lessons/{lesson_id}`, {
        params: { path: { establishment_id: e, lesson_id: id } },
      }),
    ),
};

export const entityEndpoints = { teachers, rooms, groups, subjects, lessons };
export type EntityKind = keyof typeof entityEndpoints;
export type EntityRow<K extends EntityKind> = Awaited<
  ReturnType<(typeof entityEndpoints)[K]["list"]>
>[number];
