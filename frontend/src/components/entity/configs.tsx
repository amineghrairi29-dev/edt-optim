"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import type { TimeSlot } from "@/api/client";
import type { EntityKind, EntityRow } from "@/api/endpoints";
import { useEntities, useSemester, useSubjectColours } from "@/api/queries";
import { SubjectColourPicker } from "@/components/subject-colour-picker";
import { SubjectSwatch } from "@/components/subject-swatch";
import {
  formatHours,
  formatRhythm,
  parseHours,
  parseRhythm,
  rhythmFor,
  sessionsOf,
} from "@/lib/rhythm";
import { completeColours, type TileName } from "@/lib/tiles";

import type { FieldSpec, FormValues } from "./entity-form";

export interface Column<R> {
  /** Key of the header label in the "fields" messages. */
  header:
    | "id"
    | "name"
    | "capacity"
    | "kind"
    | "size"
    | "room_kind"
    | "section_id"
    | "group_id"
    | "subgroup_id"
    | "audience"
    | "session_kind"
    | "groupsCount"
    | "subject_id"
    | "teacher_id"
    | "rhythm"
    | "duration"
    | "slots"
    | "unavailable"
    | "color";
  cell: (row: R) => ReactNode;
  numeric?: boolean;
}

export interface EntityConfig<R> {
  fields: readonly FieldSpec[];
  defaults: FormValues;
  toValues: (row: R) => FormValues;
  /** Body of the create call (with id). Update sends the same without id. */
  toBody: (values: FormValues) => Record<string, unknown>;
  columns: readonly Column<R>[];
}

const ID_PATTERN = "[A-Za-z0-9_\\-]+";
const KIND_PATTERN = "[a-z0-9_]+";

const str = (values: FormValues, name: string) => String(values[name] ?? "").trim();
/** "" stays "" so that the API reports a missing or invalid number on the right field. */
const num = (values: FormValues, name: string) => {
  const raw = str(values, name);
  return raw === "" || Number.isNaN(Number(raw)) ? raw : Number(raw);
};
const slots = (values: FormValues, name: string) => (values[name] ?? []) as TimeSlot[];
/** An optional value: null when empty (the API then uses the default). */
const opt = (values: FormValues, name: string) => str(values, name) || null;
const optNum = (values: FormValues, name: string) => (str(values, name) ? num(values, name) : null);

/** A lesson gives its volume (hours per semester) or its rhythm. A text that is not a
 * rhythm or a number is sent as typed: the API reports it on its field. */
function rhythmBody(rhythm: string, volume: string): Record<string, unknown> {
  if (volume) {
    const hours = parseHours(volume);
    return { volume_h: Number.isNaN(hours) ? volume : hours };
  }
  const sessions = parseRhythm(rhythm);
  if (!sessions) return { sessions_per_week: rhythm };
  return { sessions_per_week: sessions.weekly, fortnightly_sessions: sessions.fortnightly };
}

const SESSION_KINDS = ["C", "TD", "TP", "CI"] as const;
type AudienceLevel = "section" | "group" | "subgroup";
const AUDIENCE_KEYS = {
  section: "section_id",
  group: "group_id",
  subgroup: "subgroup_id",
} as const;

/** A lesson's audience as one select value: "group:G1". */
function audienceValue(r: {
  section_id?: string | null;
  group_id?: string | null;
  subgroup_id?: string | null;
}) {
  if (r.section_id) return `section:${r.section_id}`;
  if (r.subgroup_id) return `subgroup:${r.subgroup_id}`;
  return r.group_id ? `group:${r.group_id}` : "";
}
function audienceBody(value: string) {
  const [level, ...rest] = value.split(":");
  const key = AUDIENCE_KEYS[level as AudienceLevel] ?? "group_id";
  return { [key]: rest.join(":") };
}
const optionalKind = (name: string): FieldSpec => ({
  name,
  kind: "text",
  pattern: KIND_PATTERN,
  maxLength: 64,
  hint: "optionalKindHint",
});

const idField: FieldSpec = {
  name: "id",
  kind: "text",
  required: true,
  pattern: ID_PATTERN,
  maxLength: 64,
  hint: "idHint",
  createOnly: true,
};
const nameField: FieldSpec = { name: "name", kind: "text", required: true, maxLength: 200 };

function SlotSummary({ unavailable, avoid }: { unavailable: TimeSlot[]; avoid?: TimeSlot[] }) {
  const t = useTranslations("entities");
  const parts: string[] = [];
  if (unavailable.length) parts.push(t("unavailableCount", { count: unavailable.length }));
  if (avoid?.length) parts.push(t("avoidCount", { count: avoid.length }));
  return (
    <span className="text-[13px] text-muted-foreground">
      {parts.length ? parts.join(" · ") : t("noSlots")}
    </span>
  );
}

type Configs = { [K in EntityKind]: EntityConfig<EntityRow<K>> };

/** Per-entity screens. Lessons need the other lists for their selects and names. */
export function useEntityConfig<K extends EntityKind>(
  e: string,
  kind: K,
): EntityConfig<EntityRow<K>> {
  const tk = useTranslations("sessionKinds");
  const tl = useTranslations("audienceLevels");
  const needsRefs = kind === "lessons";
  const sections = useEntities(
    e,
    "sections",
    needsRefs || kind === "groups" || kind === "sections",
  );
  const groups = useEntities(
    e,
    "groups",
    needsRefs || kind === "subgroups" || kind === "sections" || kind === "groups",
  );
  const subgroups = useEntities(e, "subgroups", needsRefs || kind === "groups");
  const needsColours = needsRefs || kind === "subjects";
  const subjects = useEntities(e, "subjects", needsColours);
  const stored = useSubjectColours(e, needsColours).data;
  const tiles = completeColours(
    (subjects.data ?? []).map((s) => s.id),
    stored,
  );
  const tileOf = (id: string): TileName => tiles.get(id) ?? "cobalt";
  /** Names of the subjects holding each colour, but `except`. */
  const usedBy = (except: string) => {
    const users = new Map<TileName, string[]>();
    for (const s of subjects.data ?? []) {
      if (s.id === except) continue;
      const colour = tileOf(s.id);
      users.set(colour, [...(users.get(colour) ?? []), s.name]);
    }
    return users;
  };
  const teachers = useEntities(e, "teachers", needsRefs);
  const semester = useSemester(e, needsRefs).data;
  const tr = useTranslations("rhythm");
  /** "1+Q", or "42 h · 2" for a lesson given in hours (its rhythm from the table). */
  const rhythmCell = (r: EntityRow<"lessons">) => {
    if (r.volume_h === null || r.volume_h === undefined)
      return formatRhythm(sessionsOf({ ...r, sessions_per_week: r.sessions_per_week }));
    const line = rhythmFor(semester, r.volume_h, r.duration ?? 1);
    const hours = tr("hours", { hours: formatHours(r.volume_h) });
    return line ? (
      <span>
        {hours}{" "}
        <span className="text-muted-foreground">
          {tr("resolved", { rhythm: formatRhythm(sessionsOf(line)) })}
        </span>
      </span>
    ) : (
      <span>
        {hours} <span className="text-danger">{tr("resolved", { rhythm: tr("noLine") })}</span>
      </span>
    );
  };
  const nameOf = <R extends { id: string; name: string }>(rows: R[] | undefined, id: string) =>
    rows?.find((r) => r.id === id)?.name ?? id;

  const configs: Configs = {
    teachers: {
      fields: [
        idField,
        nameField,
        { name: "slots", kind: "slots", states: ["unavailable", "avoid"] },
      ],
      defaults: { id: "", name: "", unavailable: [], avoid: [] },
      toValues: (r) => ({ id: r.id, name: r.name, unavailable: r.unavailable, avoid: r.avoid }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        unavailable: slots(v, "unavailable"),
        avoid: slots(v, "avoid"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        {
          header: "slots",
          cell: (r) => <SlotSummary unavailable={r.unavailable} avoid={r.avoid} />,
        },
      ],
    },
    rooms: {
      fields: [
        idField,
        nameField,
        { name: "capacity", kind: "number", min: 1, required: true },
        {
          name: "kind",
          kind: "text",
          required: true,
          pattern: KIND_PATTERN,
          maxLength: 64,
          hint: "kindHint",
        },
        { name: "slots", kind: "slots", states: ["unavailable"] },
      ],
      defaults: { id: "", name: "", capacity: "", kind: "standard", unavailable: [] },
      toValues: (r) => ({
        id: r.id,
        name: r.name,
        capacity: String(r.capacity),
        kind: r.kind ?? "standard",
        unavailable: r.unavailable ?? [],
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        capacity: num(v, "capacity"),
        kind: str(v, "kind"),
        unavailable: slots(v, "unavailable"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        { header: "capacity", cell: (r) => r.capacity, numeric: true },
        { header: "kind", cell: (r) => r.kind },
        { header: "unavailable", cell: (r) => <SlotSummary unavailable={r.unavailable ?? []} /> },
      ],
    },
    sections: {
      fields: [idField, nameField, { name: "slots", kind: "slots", states: ["unavailable"] }],
      defaults: { id: "", name: "", unavailable: [] },
      toValues: (r) => ({ id: r.id, name: r.name, unavailable: r.unavailable ?? [] }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        unavailable: slots(v, "unavailable"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        {
          header: "groupsCount",
          cell: (r) => (groups.data ?? []).filter((g) => g.section_id === r.id).length,
          numeric: true,
        },
        { header: "unavailable", cell: (r) => <SlotSummary unavailable={r.unavailable ?? []} /> },
      ],
    },
    groups: {
      fields: [
        idField,
        nameField,
        {
          name: "section_id",
          kind: "select",
          required: true,
          options: (sections.data ?? []).map((c) => ({
            value: c.id,
            label: `${c.name} (${c.id})`,
          })),
        },
        { name: "size", kind: "number", min: 1, hint: "sizeHint" },
        { name: "slots", kind: "slots", states: ["unavailable"] },
      ],
      defaults: { id: "", name: "", section_id: "", size: "", unavailable: [] },
      toValues: (r) => ({
        id: r.id,
        name: r.name,
        section_id: r.section_id,
        size: r.size == null ? "" : String(r.size),
        unavailable: r.unavailable ?? [],
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        section_id: str(v, "section_id"),
        size: optNum(v, "size"),
        unavailable: slots(v, "unavailable"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        { header: "section_id", cell: (r) => nameOf(sections.data, r.section_id) },
        {
          header: "size",
          cell: (r) => {
            const subs = (subgroups.data ?? []).filter((u) => u.group_id === r.id);
            if (!subs.length) return r.size ?? "—";
            return `${subs.reduce((n, u) => n + u.size, 0)} (${subs.map((u) => u.name).join(" + ")})`;
          },
          numeric: true,
        },
        { header: "unavailable", cell: (r) => <SlotSummary unavailable={r.unavailable ?? []} /> },
      ],
    },
    subgroups: {
      fields: [
        idField,
        nameField,
        {
          name: "group_id",
          kind: "select",
          required: true,
          options: (groups.data ?? []).map((g) => ({ value: g.id, label: `${g.name} (${g.id})` })),
        },
        { name: "size", kind: "number", min: 1, required: true },
        { name: "slots", kind: "slots", states: ["unavailable"] },
      ],
      defaults: { id: "", name: "", group_id: "", size: "", unavailable: [] },
      toValues: (r) => ({
        id: r.id,
        name: r.name,
        group_id: r.group_id,
        size: String(r.size),
        unavailable: r.unavailable ?? [],
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        group_id: str(v, "group_id"),
        size: num(v, "size"),
        unavailable: slots(v, "unavailable"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        { header: "group_id", cell: (r) => nameOf(groups.data, r.group_id) },
        { header: "size", cell: (r) => r.size, numeric: true },
        { header: "unavailable", cell: (r) => <SlotSummary unavailable={r.unavailable ?? []} /> },
      ],
    },
    subjects: {
      fields: [
        idField,
        nameField,
        optionalKind("room_kind_any"),
        ...SESSION_KINDS.map((k) => optionalKind(`room_kind_${k}`)),
      ],
      defaults: {
        id: "",
        name: "",
        room_kind_any: "",
        ...Object.fromEntries(SESSION_KINDS.map((k) => [`room_kind_${k}`, ""])),
      },
      toValues: (r) => ({
        id: r.id,
        name: r.name,
        room_kind_any: r.room_kind ?? "",
        ...Object.fromEntries(
          SESSION_KINDS.map((k) => [`room_kind_${k}`, r.room_kinds?.[k] ?? ""]),
        ),
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        room_kind: opt(v, "room_kind_any"),
        room_kinds: Object.fromEntries(SESSION_KINDS.map((k) => [k, opt(v, `room_kind_${k}`)])),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => <SubjectSwatch tile={tileOf(r.id)} name={r.name} /> },
        {
          header: "room_kind",
          cell: (r) =>
            [
              r.room_kind ?? "—",
              ...SESSION_KINDS.filter((k) => r.room_kinds?.[k]).map(
                (k) => `${k} : ${r.room_kinds?.[k]}`,
              ),
            ].join(" · "),
        },
        {
          header: "color",
          cell: (r) => (
            <SubjectColourPicker
              establishmentId={e}
              subjectId={r.id}
              subjectName={r.name}
              colour={tileOf(r.id)}
              usedBy={usedBy(r.id)}
            />
          ),
        },
      ],
    },
    lessons: {
      fields: [
        idField,
        {
          name: "audience",
          kind: "select",
          required: true,
          hint: "audienceHint",
          options: [
            ...(sections.data ?? []).map((c) => ({
              value: `section:${c.id}`,
              label: `${tl("section")} · ${c.name} (${c.id})`,
            })),
            ...(groups.data ?? []).map((g) => ({
              value: `group:${g.id}`,
              label: `${tl("group")} · ${g.name} (${g.id})`,
            })),
            ...(subgroups.data ?? []).map((u) => ({
              value: `subgroup:${u.id}`,
              label: `${tl("subgroup")} · ${u.name} (${u.id})`,
            })),
          ],
        },
        {
          name: "session_kind",
          kind: "select",
          required: true,
          options: SESSION_KINDS.map((k) => ({ value: k, label: tk(k) })),
        },
        {
          name: "subject_id",
          kind: "select",
          required: true,
          options: (subjects.data ?? []).map((s) => ({
            value: s.id,
            label: <SubjectSwatch tile={tileOf(s.id)} name={`${s.name} (${s.id})`} />,
          })),
        },
        {
          name: "teacher_id",
          kind: "select",
          required: true,
          options: (teachers.data ?? []).map((t) => ({
            value: t.id,
            label: `${t.name} (${t.id})`,
          })),
        },
        { name: "rhythm", kind: "text", maxLength: 16, hint: "rhythmHint" },
        { name: "volume_h", kind: "text", maxLength: 16, hint: "volumeHint" },
        { name: "duration", kind: "number", min: 1, required: true },
        optionalKind("lesson_room_kind"),
      ],
      defaults: {
        id: "",
        audience: "",
        session_kind: "TD",
        subject_id: "",
        teacher_id: "",
        rhythm: "1",
        volume_h: "",
        duration: "1",
        lesson_room_kind: "",
      },
      toValues: (r) => ({
        id: r.id,
        audience: audienceValue(r),
        session_kind: r.kind ?? "TD",
        subject_id: r.subject_id,
        teacher_id: r.teacher_id,
        rhythm: r.volume_h === null || r.volume_h === undefined ? formatRhythm(sessionsOf(r)) : "",
        volume_h: r.volume_h === null || r.volume_h === undefined ? "" : formatHours(r.volume_h),
        duration: String(r.duration ?? 1),
        lesson_room_kind: r.room_kind ?? "",
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        ...audienceBody(str(v, "audience")),
        kind: str(v, "session_kind"),
        subject_id: str(v, "subject_id"),
        teacher_id: str(v, "teacher_id"),
        ...rhythmBody(str(v, "rhythm"), str(v, "volume_h")),
        duration: num(v, "duration"),
        room_kind: opt(v, "lesson_room_kind"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        {
          header: "audience",
          cell: (r) => {
            const [level, id] = audienceValue(r).split(":") as [AudienceLevel, string];
            const rows = { section: sections.data, group: groups.data, subgroup: subgroups.data };
            return `${tl(level)} · ${nameOf(rows[level], id)}`;
          },
        },
        { header: "session_kind", cell: (r) => r.kind ?? "TD" },
        {
          header: "subject_id",
          cell: (r) => (
            <SubjectSwatch tile={tileOf(r.subject_id)} name={nameOf(subjects.data, r.subject_id)} />
          ),
        },
        { header: "teacher_id", cell: (r) => nameOf(teachers.data, r.teacher_id) },
        { header: "rhythm", cell: rhythmCell },
        { header: "duration", cell: (r) => r.duration ?? 1, numeric: true },
      ],
    },
  };
  return configs[kind];
}
