/** Every call of the screens, typed by the generated OpenAPI schema. */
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
  getSessionRoomKinds: (e: string) => unwrap(api.GET(`${E}/session-room-kinds`, at(e))),
  putSessionRoomKinds: (e: string, body: Schemas["SessionRoomKinds"]) =>
    unwrap(api.PUT(`${E}/session-room-kinds`, { ...at(e), body })),
  getSemester: (e: string) => unwrap(api.GET(`${E}/semester`, at(e))),
  putSemester: (e: string, body: Schemas["SemesterSettings"]) =>
    unwrap(api.PUT(`${E}/semester`, { ...at(e), body })),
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

/** Excel exchange. Downloads are plain links (same origin through the /api rewrite). */
export const excel = {
  templateUrl: "/api/excel/template",
  exportUrl: (e: string) => `/api/establishments/${encodeURIComponent(e)}/export.xlsx`,
  /**
   * Reads a workbook and returns what an import would write; nothing is stored. Without
   * `naming`, the group-name decisions remembered for the establishment are applied.
   */
  preview: (e: string, file: File, naming?: Schemas["NamingChoices"]) =>
    unwrap(
      api.POST(`${E}/excel/preview`, {
        ...at(e),
        // The schema types the binary part as a string; the serializer sends the File.
        body: { file: "" },
        bodySerializer: () => {
          const form = new FormData();
          form.append("file", file);
          if (naming) form.append("naming", JSON.stringify(naming));
          return form;
        },
      }),
    ),
  /** Writes the previewed Instance and remembers its group-name decisions. */
  import: (e: string, body: Schemas["ExcelImport"], replace: boolean) =>
    unwrap(
      api.POST(`${E}/excel/import`, {
        params: { path: { establishment_id: e }, query: { replace } },
        body,
      }),
    ),
};

/** Group-name decisions remembered from the Excel imports (admins). */
export const groupAliases = {
  list: (e: string) => unwrap(api.GET(`${E}/group-aliases`, at(e))),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/group-aliases/{alias_id}`, {
        params: { path: { establishment_id: e, alias_id: id } },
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

export const sections = {
  list: (e: string) => unwrap(api.GET(`${E}/sections`, at(e))),
  create: (e: string, body: Schemas["Section"]) =>
    unwrap(api.POST(`${E}/sections`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["SectionUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/sections/{section_id}`, {
        params: { path: { establishment_id: e, section_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/sections/{section_id}`, {
        params: { path: { establishment_id: e, section_id: id } },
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

export const subgroups = {
  list: (e: string) => unwrap(api.GET(`${E}/subgroups`, at(e))),
  create: (e: string, body: Schemas["Subgroup"]) =>
    unwrap(api.POST(`${E}/subgroups`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["SubgroupUpdate"]) =>
    unwrap(
      api.PATCH(`${E}/subgroups/{subgroup_id}`, {
        params: { path: { establishment_id: e, subgroup_id: id } },
        body,
      }),
    ),
  remove: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/subgroups/{subgroup_id}`, {
        params: { path: { establishment_id: e, subgroup_id: id } },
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

/** Colours of the subjects (UI side, never in the Instance). */
export const subjectColours = {
  list: (e: string) => unwrap(api.GET(`${E}/subject-colours`, at(e))),
  set: (e: string, id: string, colour: Schemas["TileName"]) =>
    unwrap(
      api.PUT(`${E}/subjects/{subject_id}/colour`, {
        params: { path: { establishment_id: e, subject_id: id } },
        body: { colour },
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

const run = (establishment_id: string, run_id: string) => ({
  params: { path: { establishment_id, run_id } },
});

export const solves = {
  list: (e: string) => unwrap(api.GET(`${E}/solves`, at(e))),
  durations: (e: string) => unwrap(api.GET(`${E}/solves/durations`, at(e))),
  get: (e: string, id: string) => unwrap(api.GET(`${E}/solves/{run_id}`, run(e, id))),
  start: (e: string, timeLimitS: number) =>
    unwrap(
      api.POST(`${E}/solves`, {
        ...at(e),
        body: { time_limit_s: timeLimitS, mode: "auto", seed: 0 },
      }),
    ),
  cancel: (e: string, id: string) => unwrap(api.POST(`${E}/solves/{run_id}/cancel`, run(e, id))),
  assignments: (e: string, id: string) =>
    unwrap(api.GET(`${E}/solves/{run_id}/assignments`, run(e, id))),
  instance: (e: string, id: string) => unwrap(api.GET(`${E}/solves/{run_id}/instance`, run(e, id))),
  /** URL of the SSE stream (same origin, through the /api rewrite). */
  eventsUrl: (e: string, id: string, lastEventId?: string | null) => {
    const base = `/api/establishments/${encodeURIComponent(e)}/solves/${encodeURIComponent(id)}/events`;
    return lastEventId ? `${base}?last_event_id=${encodeURIComponent(lastEventId)}` : base;
  },
};

const term = (establishment_id: string, term_id: string) => ({
  params: { path: { establishment_id, term_id } },
});
const version = (establishment_id: string, version_id: string) => ({
  params: { path: { establishment_id, version_id } },
});

/** Terms (semesters): the versions of a timetable belong to one. */
export const terms = {
  list: (e: string) => unwrap(api.GET(`${E}/terms`, at(e))),
  create: (e: string, body: Schemas["TermCreate"]) =>
    unwrap(api.POST(`${E}/terms`, { ...at(e), body })),
  update: (e: string, id: string, body: Schemas["TermUpdate"]) =>
    unwrap(api.PATCH(`${E}/terms/{term_id}`, { ...term(e, id), body })),
};

/** A term's dashboard: its published version's indicators and its scenarios. */
export const dashboard = {
  read: (e: string, termId: string) =>
    unwrap(api.GET(`${E}/terms/{term_id}/dashboard`, term(e, termId))),
};

const scenario = (establishment_id: string, term_id: string, scenario_id: string) => ({
  params: { path: { establishment_id, term_id, scenario_id } },
});
const S = `${E}/terms/{term_id}/scenarios` as const;

/** What-if scenarios of a term: a frozen copy of a version and named changes. */
export const scenarios = {
  list: (e: string, termId: string) => unwrap(api.GET(S, term(e, termId))),
  get: (e: string, termId: string, id: string) =>
    unwrap(api.GET(`${S}/{scenario_id}`, scenario(e, termId, id))),
  create: (e: string, termId: string, body: Schemas["ScenarioCreate"]) =>
    unwrap(api.POST(S, { ...term(e, termId), body })),
  update: (e: string, termId: string, id: string, body: Schemas["ScenarioUpdate"]) =>
    unwrap(api.PATCH(`${S}/{scenario_id}`, { ...scenario(e, termId, id), body })),
  remove: (e: string, termId: string, id: string) =>
    unwrap(api.DELETE(`${S}/{scenario_id}`, scenario(e, termId, id))),
  solve: (e: string, termId: string, id: string, body: Schemas["SolveRequest"]) =>
    unwrap(api.POST(`${S}/{scenario_id}/solves`, { ...scenario(e, termId, id), body })),
  comparison: (e: string, termId: string, id: string) =>
    unwrap(api.GET(`${S}/{scenario_id}/comparison`, scenario(e, termId, id))),
};

const interpretation = (establishment_id: string, interpretation_id: string) => ({
  params: { path: { establishment_id, interpretation_id } },
});

/** Constraints typed in natural language: read, never applied (the page confirms each). */
export const nlp = {
  interpret: (e: string, body: Schemas["NlpInterpretCreate"]) =>
    unwrap(api.POST(`${E}/nlp/interpretations`, { ...at(e), body })),
  get: (e: string, id: string) =>
    unwrap(api.GET(`${E}/nlp/interpretations/{interpretation_id}`, interpretation(e, id))),
  decide: (e: string, id: string, body: Schemas["NlpDecisions"]) =>
    unwrap(
      api.PUT(`${E}/nlp/interpretations/{interpretation_id}/decisions`, {
        ...interpretation(e, id),
        body,
      }),
    ),
  settings: (e: string) => unwrap(api.GET(`${E}/nlp/settings`, at(e))),
  updateSettings: (e: string, body: Schemas["NlpSettingsUpdate"]) =>
    unwrap(api.PUT(`${E}/nlp/settings`, { ...at(e), body })),
};

/** Versions of a timetable: drafts, publication, manual edits, changes. */
export const versions = {
  list: (e: string, termId?: string) =>
    unwrap(
      api.GET(`${E}/versions`, {
        params: { path: { establishment_id: e }, query: termId ? { term_id: termId } : {} },
      }),
    ),
  create: (e: string, body: Schemas["VersionCreate"]) =>
    unwrap(api.POST(`${E}/versions`, { ...at(e), body })),
  get: (e: string, id: string) => unwrap(api.GET(`${E}/versions/{version_id}`, version(e, id))),
  remove: (e: string, id: string) =>
    unwrap(api.DELETE(`${E}/versions/{version_id}`, version(e, id))),
  assignments: (e: string, id: string) =>
    unwrap(api.GET(`${E}/versions/{version_id}/assignments`, version(e, id))),
  instance: (e: string, id: string) =>
    unwrap(api.GET(`${E}/versions/{version_id}/instance`, version(e, id))),
  publish: (e: string, id: string, expectedPublishedId: string | null, confirm = false) =>
    unwrap(
      api.POST(`${E}/versions/{version_id}/publish`, {
        ...version(e, id),
        body: { expected_published_id: expectedPublishedId, confirm_scenario_changes: confirm },
      }),
    ),
  diff: (e: string, id: string, against?: string) =>
    unwrap(
      api.GET(`${E}/versions/{version_id}/diff`, {
        params: {
          path: { establishment_id: e, version_id: id },
          query: against ? { against } : {},
        },
      }),
    ),
  edits: (e: string, id: string) =>
    unwrap(api.GET(`${E}/versions/{version_id}/edits`, version(e, id))),
  preview: (e: string, id: string, body: Schemas["Edit"]) =>
    unwrap(api.POST(`${E}/versions/{version_id}/edits/preview`, { ...version(e, id), body })),
  edit: (e: string, id: string, body: Schemas["EditRequest"]) =>
    unwrap(api.POST(`${E}/versions/{version_id}/edits`, { ...version(e, id), body })),
};

const exportJob = (establishment_id: string, export_id: string) => ({
  params: { path: { establishment_id, export_id } },
});

/** Timetable exports (PDF, Excel): a job for the export worker, then a plain download. */
export const exportJobs = {
  start: (e: string, runId: string, body: Schemas["ExportRequest"]) =>
    unwrap(api.POST(`${E}/solves/{run_id}/exports`, { ...run(e, runId), body })),
  startVersion: (e: string, versionId: string, body: Schemas["ExportRequest"]) =>
    unwrap(api.POST(`${E}/versions/{version_id}/exports`, { ...version(e, versionId), body })),
  get: (e: string, id: string) => unwrap(api.GET(`${E}/exports/{export_id}`, exportJob(e, id))),
  fileUrl: (e: string, id: string) =>
    `/api/establishments/${encodeURIComponent(e)}/exports/${encodeURIComponent(id)}/file`,
};

/** The public link of an establishment (admins) and its QR codes. */
export const publicLink = {
  get: (e: string) => unwrap(api.GET(`${E}/public-link`, at(e))),
  regenerate: (e: string) => unwrap(api.POST(`${E}/public-link`, at(e))),
  revoke: (e: string) => unwrap(api.DELETE(`${E}/public-link`, at(e))),
  qrUrl: (e: string, groupId?: string) =>
    `/api/establishments/${encodeURIComponent(e)}/public-link/qr.svg` +
    (groupId ? `?group_id=${encodeURIComponent(groupId)}` : ""),
  printQrCodes: (e: string, groupIds: string[] | null = null) =>
    unwrap(api.POST(`${E}/public-link/qr-codes`, { ...at(e), body: { group_ids: groupIds } })),
};

/** The charter of an establishment: colours, fonts, logo (PNG). */
export const branding = {
  catalogue: () => unwrap(api.GET("/branding/catalogue")),
  get: (e: string) => unwrap(api.GET(`${E}/branding`, at(e))),
  put: (e: string, body: Schemas["BrandingInput"]) =>
    unwrap(api.PUT(`${E}/branding`, { ...at(e), body })),
  reset: (e: string) => unwrap(api.DELETE(`${E}/branding`, at(e))),
  preview: (e: string, body: Schemas["BrandingInput"]) =>
    unwrap(api.POST(`${E}/branding/preview`, { ...at(e), body })),
  putLogo: (e: string, file: File) =>
    unwrap(
      api.PUT(`${E}/branding/logo`, {
        ...at(e),
        // The schema types the binary part as a string; the serializer sends the File.
        body: { file: "" },
        bodySerializer: () => {
          const form = new FormData();
          form.append("file", file);
          return form;
        },
      }),
    ),
  deleteLogo: (e: string) => unwrap(api.DELETE(`${E}/branding/logo`, at(e))),
  logoPath: (e: string) => `/establishments/${encodeURIComponent(e)}/branding/logo`,
};

/** Public pages: no account, the establishment's token. */
export const publicPages = {
  index: (token: string) => unwrap(api.GET("/public/{token}", { params: { path: { token } } })),
  group: (token: string, groupId: string, subgroup: string | null) =>
    unwrap(
      api.GET("/public/{token}/groups/{group_id}", {
        params: {
          path: { token, group_id: groupId },
          query: subgroup ? { subgroup } : {},
        },
      }),
    ),
  calendarPath: (token: string, groupId: string, subgroup: string | null) =>
    `/api/public/${encodeURIComponent(token)}/groups/${encodeURIComponent(groupId)}/calendar.ics` +
    (subgroup ? `?subgroup=${encodeURIComponent(subgroup)}` : ""),
};

/** Session and single-use links. */
export const auth = {
  login: (body: Schemas["LoginRequest"]) => unwrap(api.POST("/auth/login", { body })),
  logout: () => unwrap(api.POST("/auth/logout")),
  me: () => unwrap(api.GET("/auth/me")),
  changePassword: (body: Schemas["PasswordChange"]) => unwrap(api.POST("/auth/password", { body })),
  inspectLink: (token: string) => unwrap(api.POST("/auth/links/inspect", { body: { token } })),
  acceptLink: (body: Schemas["LinkAccept"]) => unwrap(api.POST("/auth/links/accept", { body })),
};

const member = (establishment_id: string, user_id: string) => ({
  params: { path: { establishment_id, user_id } },
});

/** Members of an establishment and invitations (admins). */
export const members = {
  list: (e: string) => unwrap(api.GET(`${E}/members`, at(e))),
  setRole: (e: string, userId: string, role: Schemas["Role"]) =>
    unwrap(api.PATCH(`${E}/members/{user_id}`, { ...member(e, userId), body: { role } })),
  remove: (e: string, userId: string) =>
    unwrap(api.DELETE(`${E}/members/{user_id}`, member(e, userId))),
  resetLink: (e: string, userId: string) =>
    unwrap(api.POST(`${E}/members/{user_id}/password-reset`, member(e, userId))),
  invitations: (e: string) => unwrap(api.GET(`${E}/invitations`, at(e))),
  invite: (e: string, body: Schemas["InvitationCreate"]) =>
    unwrap(api.POST(`${E}/invitations`, { ...at(e), body })),
  revoke: (e: string, id: string) =>
    unwrap(
      api.DELETE(`${E}/invitations/{invitation_id}`, {
        params: { path: { establishment_id: e, invitation_id: id } },
      }),
    ),
};

export const entityEndpoints = {
  teachers,
  rooms,
  sections,
  groups,
  subgroups,
  subjects,
  lessons,
};
export type EntityKind = keyof typeof entityEndpoints;
export type EntityRow<K extends EntityKind> = Awaited<
  ReturnType<(typeof entityEndpoints)[K]["list"]>
>[number];
