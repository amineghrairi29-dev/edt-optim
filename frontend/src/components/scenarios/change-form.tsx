"use client";

import { Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";

import type { Day, Instance, ScenarioChange } from "@/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import { CHANGE_TYPES, WEIGHTS } from "./change-text";

type ChangeType = (typeof CHANGE_TYPES)[number];
/** Options by name; the code is added only to tell two homonyms apart. */
function byName(items: readonly { id: string; name?: string | null }[]) {
  const seen = new Map<string, number>();
  for (const item of items) seen.set(item.name ?? "", (seen.get(item.name ?? "") ?? 0) + 1);
  return items.map((item) => ({
    value: item.id,
    label: !item.name
      ? item.id
      : (seen.get(item.name) ?? 0) > 1
        ? `${item.name} (${item.id})`
        : item.name,
  }));
}

const ALL_DAYS: Day[] = ["MON", "TUE", "WED", "THU", "FRI", "SAT"];
const WHOLE = "whole";

export interface Draft {
  type: ChangeType;
  label: string;
  target: string; // room, teacher or model group
  day: Day;
  period: string; // a period index, or WHOLE
  id: string; // new room or group id
  name: string;
  capacity: string;
  criterion: (typeof WEIGHTS)[number];
  value: string;
}

export const EMPTY: Draft = {
  type: "remove_room",
  label: "",
  target: "",
  day: "MON",
  period: WHOLE,
  id: "",
  name: "",
  capacity: "",
  criterion: "group_gap",
  value: "0",
};

/** The change a form describes, or null while a field is missing. */
export function toChange(d: Draft): ScenarioChange | null {
  const label = d.label.trim() || null;
  const slot = { day: d.day, period: d.period === WHOLE ? null : Number(d.period) };
  const count = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text.trim()) : null);
  switch (d.type) {
    case "remove_room":
      return d.target ? { type: d.type, label, room_id: d.target } : null;
    case "add_room": {
      const capacity = count(d.capacity);
      if (!d.id.trim() || !d.name.trim() || !capacity) return null;
      return {
        type: d.type,
        label,
        room: {
          id: d.id.trim(),
          name: d.name.trim(),
          capacity,
          kind: "standard",
          unavailable: [],
        },
      };
    }
    case "teacher_unavailable":
    case "teacher_avoid":
      return d.target ? { type: d.type, label, teacher_id: d.target, slots: [slot] } : null;
    case "close_slot":
    case "open_slot":
      return { type: d.type, label, slot };
    case "set_weight": {
      const value = count(d.value);
      return value === null || value > 1000
        ? null
        : { type: d.type, label, criterion: d.criterion, value };
    }
    case "add_group": {
      if (!d.target || !d.id.trim() || !d.name.trim()) return null;
      return {
        type: d.type,
        label,
        group_id: d.id.trim(),
        name: d.name.trim(),
        like_group_id: d.target,
        size: null,
      };
    }
  }
}

/** Add a named change to a scenario. Ids are picked from the scenario's base. */
export function ChangeForm({
  base,
  onAdd,
  pending,
}: {
  base: Instance | undefined;
  onAdd: (change: ScenarioChange) => void;
  pending: boolean;
}) {
  const t = useTranslations("scenarios.form");
  const kinds = useTranslations("scenarios.types");
  const days = useTranslations("days");
  const settings = useTranslations("settings");
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const id = useId();
  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const change = toChange(draft);
  const periods = base?.grid.periods.length ?? 0;
  const gridDays = base?.grid.days ?? ALL_DAYS;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!change) return;
    onAdd(change);
    setDraft({ ...EMPTY, type: draft.type });
  };

  const choice = (
    name: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: { value: string; label: string }[],
  ) => (
    <div className="flex flex-col gap-1.5">
      <Label id={`${id}-${name}`}>{label}</Label>
      <Select value={value || undefined} onValueChange={onChange}>
        <SelectTrigger aria-labelledby={`${id}-${name}`} className="min-w-44">
          <SelectValue placeholder={t("choose")} />
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
  const text = (name: keyof Draft, label: string, props: { inputMode?: "numeric" } = {}) => (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={`${id}-${name}`}>{label}</Label>
      <Input
        id={`${id}-${name}`}
        value={draft[name]}
        onChange={(event) => set({ [name]: event.target.value })}
        {...props}
      />
    </div>
  );
  const slotFields = (dayOptions: readonly Day[]) => (
    <>
      {choice(
        "day",
        t("day"),
        draft.day,
        (day) => set({ day: day as Day }),
        dayOptions.map((d) => ({ value: d, label: days(d) })),
      )}
      {choice("period", t("period"), draft.period, (period) => set({ period }), [
        { value: WHOLE, label: t("wholeDay") },
        ...Array.from({ length: periods }, (_, p) => ({
          value: String(p),
          label: t("periodN", { n: p + 1 }),
        })),
      ])}
    </>
  );

  return (
    <form
      onSubmit={submit}
      aria-label={t("title")}
      className="flex flex-col gap-4 rounded-md border border-border p-4"
    >
      <div className="flex flex-wrap items-end gap-3">
        {choice(
          "type",
          t("type"),
          draft.type,
          (type) => setDraft({ ...EMPTY, type: type as ChangeType }),
          CHANGE_TYPES.map((value) => ({ value, label: kinds(value) })),
        )}
        {draft.type === "remove_room" &&
          choice(
            "room",
            t("room"),
            draft.target,
            (target) => set({ target }),
            byName(base?.rooms ?? []),
          )}
        {draft.type === "add_room" && (
          <>
            {text("id", t("roomId"))}
            {text("name", t("name"))}
            {text("capacity", t("capacity"), { inputMode: "numeric" })}
          </>
        )}
        {(draft.type === "teacher_unavailable" || draft.type === "teacher_avoid") && (
          <>
            {choice(
              "teacher",
              t("teacher"),
              draft.target,
              (target) => set({ target }),
              byName(base?.teachers ?? []),
            )}
            {slotFields(gridDays)}
          </>
        )}
        {draft.type === "close_slot" && slotFields(gridDays)}
        {draft.type === "open_slot" && slotFields(ALL_DAYS)}
        {draft.type === "set_weight" && (
          <>
            {choice(
              "criterion",
              t("criterion"),
              draft.criterion,
              (criterion) => set({ criterion: criterion as Draft["criterion"] }),
              WEIGHTS.map((w) => ({ value: w, label: settings(w) })),
            )}
            {text("value", t("value"), { inputMode: "numeric" })}
          </>
        )}
        {draft.type === "add_group" && (
          <>
            {choice(
              "like",
              t("like"),
              draft.target,
              (target) => set({ target }),
              byName(base?.groups ?? []),
            )}
            {text("id", t("groupId"))}
            {text("name", t("name"))}
          </>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-64 flex-1 flex-col gap-1.5">
          <Label htmlFor={`${id}-label`}>{t("label")}</Label>
          <Input
            id={`${id}-label`}
            value={draft.label}
            placeholder={t("labelHint")}
            onChange={(event) => set({ label: event.target.value })}
            maxLength={200}
          />
        </div>
        <Button type="submit" disabled={!change || pending}>
          <Plus aria-hidden="true" />
          {t("add")}
        </Button>
      </div>
    </form>
  );
}
