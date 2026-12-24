"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import type { ErrorItem, TimeGrid, TimeSlot } from "@/api/client";
import { SlotGrid, type SlotState } from "@/components/slot-grid";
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
import { problemToFieldErrors } from "@/lib/problems";
import { useErrorText } from "@/lib/use-error-text";

export type FormValues = Record<string, string | TimeSlot[]>;

type FieldHint =
  | "idHint"
  | "kindHint"
  | "sizeHint"
  | "audienceHint"
  | "optionalKindHint"
  | "rhythmHint"
  | "volumeHint";

/** Value of the "None" option of a select that is not required (Radix needs a non-empty one). */
const NONE = "__none";

export type FieldSpec =
  | {
      name: string;
      kind: "text";
      required?: boolean;
      pattern?: string;
      maxLength?: number;
      hint?: FieldHint;
      /** Shown only when creating: ids cannot change (V1). */
      createOnly?: boolean;
    }
  | { name: string; kind: "number"; min: number; required?: boolean; hint?: FieldHint }
  | {
      name: string;
      kind: "select";
      options: { value: string; label: ReactNode }[];
      /** Not required: a "None" option first, giving "". */
      required?: boolean;
      hint?: FieldHint;
    }
  | { name: "slots"; kind: "slots"; states: readonly SlotState[] };

/** Names an error item can carry, per field of the form (`slots` holds two lists). */
function errorNames(fields: readonly FieldSpec[]) {
  return fields.flatMap((f) => (f.kind === "slots" ? ["slots"] : [f.name]));
}
const ALIASES = {
  unavailable: "slots",
  avoid: "slots",
  // A lesson's rhythm (2, Q, 1+Q) is one field of the form, two of the API.
  sessions_per_week: "rhythm",
  fortnightly_sessions: "rhythm",
};

interface EntityFormProps {
  mode: "create" | "edit";
  fields: readonly FieldSpec[];
  initial: FormValues;
  grid: TimeGrid | null | undefined;
  settingsHref: string;
  /** Errors of the last attempt (problem details), placed on their fields here. */
  errors: readonly ErrorItem[];
  /** Detail of a problem without items (shown above the fields). */
  problemDetail?: string;
  pending: boolean;
  onSubmit: (values: FormValues) => void;
  onCancel: () => void;
}

export function EntityForm({
  mode,
  fields,
  initial,
  grid,
  settingsHref,
  errors,
  problemDetail,
  pending,
  onSubmit,
  onCancel,
}: EntityFormProps) {
  const t = useTranslations("fields");
  const tc = useTranslations("common");
  const ts = useTranslations("slots");
  const te = useTranslations("errors");
  const text = useErrorText();
  const formId = useId();
  const [values, setValues] = useState<FormValues>(initial);
  const placed = problemToFieldErrors(errors, errorNames(fields), ALIASES);

  const set = (name: string, value: string | TimeSlot[]) =>
    setValues((current) => ({ ...current, [name]: value }));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit(values);
  };

  const errorId = (name: string) => `${formId}-${name}-error`;
  const fieldError = (name: string) => {
    const items = placed.fields[name];
    if (!items?.length) return null;
    return (
      <p id={errorId(name)} className="text-[13px] text-danger">
        {[...new Set(items.map(text.message))].join(" ")}
      </p>
    );
  };
  const invalidProps = (name: string) =>
    placed.fields[name]?.length
      ? { "aria-invalid": true as const, "aria-describedby": errorId(name) }
      : {};

  const rest = placed.rest.map((item) => text.message(item));
  if (problemDetail && errors.length === 0) rest.push(problemDetail);
  const hasErrors = rest.length > 0 || Object.keys(placed.fields).length > 0;

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" aria-busy={pending}>
      {hasErrors && (
        <div role="alert" className="rounded-md border border-danger bg-danger/15 p-3 text-[13px]">
          <p>{te("formHasErrors")}</p>
          {rest.length > 0 && (
            <ul className="mt-1 list-disc ps-5">
              {rest.map((message, i) => (
                <li key={i}>{message}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {fields.map((field) => {
        const id = `${formId}-${field.name}`;
        if (field.kind === "text") {
          if (field.createOnly && mode === "edit") return null;
          const hintId = field.hint ? `${id}-hint` : undefined;
          const invalid = invalidProps(field.name);
          return (
            <div key={field.name} className="flex flex-col gap-1.5">
              <Label htmlFor={id}>{t(field.name as "id")}</Label>
              <Input
                id={id}
                name={field.name}
                value={values[field.name] as string}
                onChange={(e) => set(field.name, e.target.value)}
                required={field.required}
                pattern={field.pattern}
                maxLength={field.maxLength}
                {...invalid}
                aria-describedby={
                  [invalid["aria-describedby"], hintId].filter(Boolean).join(" ") || undefined
                }
              />
              {field.hint && (
                <p id={hintId} className="text-[13px] text-muted-foreground">
                  {t(field.hint)}
                </p>
              )}
              {fieldError(field.name)}
            </div>
          );
        }
        if (field.kind === "number") {
          const hintId = field.hint ? `${id}-hint` : undefined;
          const invalid = invalidProps(field.name);
          return (
            <div key={field.name} className="flex flex-col gap-1.5">
              <Label htmlFor={id}>{t(field.name as "capacity")}</Label>
              <Input
                id={id}
                name={field.name}
                type="number"
                inputMode="numeric"
                min={field.min}
                step={1}
                value={values[field.name] as string}
                onChange={(e) => set(field.name, e.target.value)}
                required={field.required}
                className="w-32"
                {...invalid}
                aria-describedby={
                  [invalid["aria-describedby"], hintId].filter(Boolean).join(" ") || undefined
                }
              />
              {field.hint && (
                <p id={hintId} className="text-[13px] text-muted-foreground">
                  {t(field.hint)}
                </p>
              )}
              {fieldError(field.name)}
            </div>
          );
        }
        if (field.kind === "select") {
          const labelId = `${id}-label`;
          return (
            <div key={field.name} className="flex flex-col gap-1.5">
              <Label id={labelId} htmlFor={id}>
                {t(field.name as "group_id")}
              </Label>
              <Select
                name={field.name}
                value={(values[field.name] as string) || (field.required ? undefined : NONE)}
                onValueChange={(value) => set(field.name, value === NONE ? "" : value)}
                required={field.required}
              >
                <SelectTrigger
                  id={id}
                  className="w-full"
                  {...invalidProps(field.name)}
                  aria-describedby={
                    [invalidProps(field.name)["aria-describedby"], field.hint && `${id}-hint`]
                      .filter(Boolean)
                      .join(" ") || undefined
                  }
                >
                  <SelectValue placeholder={t("choose")} />
                </SelectTrigger>
                <SelectContent>
                  {!field.required && <SelectItem value={NONE}>{t("none")}</SelectItem>}
                  {field.options.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {field.hint && (
                <p id={`${id}-hint`} className="text-[13px] text-muted-foreground">
                  {t(field.hint)}
                </p>
              )}
              {fieldError(field.name)}
            </div>
          );
        }
        // Slots: one grid for unavailable (and avoid, for teachers).
        const labelId = `${id}-label`;
        const legendId = `${id}-legend`;
        return (
          <div key="slots" className="flex flex-col gap-1.5">
            <span id={labelId} className="text-sm font-medium">
              {t(field.states.length > 1 ? "slots" : "unavailable")}
            </span>
            {grid ? (
              <>
                <p id={legendId} className="text-[13px] text-muted-foreground">
                  {ts(field.states.length > 1 ? "legendTeacher" : "legend")}
                </p>
                <SlotGrid
                  grid={grid}
                  states={field.states}
                  value={{
                    unavailable: values.unavailable as TimeSlot[],
                    avoid: values.avoid as TimeSlot[] | undefined,
                  }}
                  onChange={(next) => {
                    for (const state of field.states) set(state, next[state] ?? []);
                  }}
                  labelledBy={labelId}
                  describedBy={[legendId, placed.fields.slots && errorId("slots")]
                    .filter(Boolean)
                    .join(" ")}
                  invalid={Boolean(placed.fields.slots)}
                />
              </>
            ) : (
              <p className="text-[13px] text-muted-foreground">
                {ts("noGrid")}{" "}
                <Link href={settingsHref} className="text-primary underline">
                  {ts("goToSettings")}
                </Link>
              </p>
            )}
            {fieldError("slots")}
          </div>
        );
      })}

      <div className="flex justify-end gap-2 pt-2">
        <Button type="button" variant="outline" onClick={onCancel}>
          {tc("cancel")}
        </Button>
        <Button type="submit" disabled={pending}>
          {mode === "create" ? tc("create") : tc("save")}
        </Button>
      </div>
    </form>
  );
}
