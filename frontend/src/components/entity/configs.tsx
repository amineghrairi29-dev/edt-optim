"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import type { TimeSlot } from "@/api/client";
import type { EntityKind, EntityRow } from "@/api/endpoints";
import { useEntities, useSubjectColours } from "@/api/queries";
import { SubjectColourPicker } from "@/components/subject-colour-picker";
import { SubjectSwatch } from "@/components/subject-swatch";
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
    | "group_id"
    | "subject_id"
    | "teacher_id"
    | "sessions_per_week"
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
  const needsRefs = kind === "lessons";
  const groups = useEntities(e, "groups", needsRefs);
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
    groups: {
      fields: [
        idField,
        nameField,
        { name: "size", kind: "number", min: 1, required: true },
        { name: "slots", kind: "slots", states: ["unavailable"] },
      ],
      defaults: { id: "", name: "", size: "", unavailable: [] },
      toValues: (r) => ({
        id: r.id,
        name: r.name,
        size: String(r.size),
        unavailable: r.unavailable ?? [],
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        name: str(v, "name"),
        size: num(v, "size"),
        unavailable: slots(v, "unavailable"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => r.name },
        { header: "size", cell: (r) => r.size, numeric: true },
        { header: "unavailable", cell: (r) => <SlotSummary unavailable={r.unavailable ?? []} /> },
      ],
    },
    subjects: {
      fields: [
        idField,
        nameField,
        {
          name: "room_kind",
          kind: "text",
          required: true,
          pattern: KIND_PATTERN,
          maxLength: 64,
          hint: "kindHint",
        },
      ],
      defaults: { id: "", name: "", room_kind: "standard" },
      toValues: (r) => ({ id: r.id, name: r.name, room_kind: r.room_kind ?? "standard" }),
      toBody: (v) => ({ id: str(v, "id"), name: str(v, "name"), room_kind: str(v, "room_kind") }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "name", cell: (r) => <SubjectSwatch tile={tileOf(r.id)} name={r.name} /> },
        { header: "room_kind", cell: (r) => r.room_kind },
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
          name: "group_id",
          kind: "select",
          required: true,
          options: (groups.data ?? []).map((g) => ({ value: g.id, label: `${g.name} (${g.id})` })),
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
        { name: "sessions_per_week", kind: "number", min: 1, required: true },
        { name: "duration", kind: "number", min: 1, required: true },
      ],
      defaults: {
        id: "",
        group_id: "",
        subject_id: "",
        teacher_id: "",
        sessions_per_week: "1",
        duration: "1",
      },
      toValues: (r) => ({
        id: r.id,
        group_id: r.group_id ?? "",
        subject_id: r.subject_id,
        teacher_id: r.teacher_id,
        sessions_per_week: String(r.sessions_per_week),
        duration: String(r.duration ?? 1),
      }),
      toBody: (v) => ({
        id: str(v, "id"),
        group_id: str(v, "group_id"),
        subject_id: str(v, "subject_id"),
        teacher_id: str(v, "teacher_id"),
        sessions_per_week: num(v, "sessions_per_week"),
        duration: num(v, "duration"),
      }),
      columns: [
        { header: "id", cell: (r) => r.id },
        { header: "group_id", cell: (r) => nameOf(groups.data, r.group_id ?? "") },
        {
          header: "subject_id",
          cell: (r) => (
            <SubjectSwatch tile={tileOf(r.subject_id)} name={nameOf(subjects.data, r.subject_id)} />
          ),
        },
        { header: "teacher_id", cell: (r) => nameOf(teachers.data, r.teacher_id) },
        { header: "sessions_per_week", cell: (r) => r.sessions_per_week, numeric: true },
        { header: "duration", cell: (r) => r.duration ?? 1, numeric: true },
      ],
    },
  };
  return configs[kind];
}
