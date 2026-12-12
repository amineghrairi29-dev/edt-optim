"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";

import type { Instance } from "@/api/client";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { VIEW_KINDS, viewOptions, type View, type ViewKind } from "@/lib/timetable";

import { Segmented } from "./segmented";

/** By group, teacher or room, then which one. Changing the kind picks its first entry. */
export function ViewPicker({
  instance,
  view,
  onChange,
}: {
  instance: Instance;
  view: View;
  onChange: (view: View) => void;
}) {
  const t = useTranslations("timetable.view");
  const id = useId();
  const options = viewOptions(instance, view.kind);

  const changeKind = (kind: ViewKind) => {
    const first = viewOptions(instance, kind)[0];
    if (first) onChange({ kind, id: first.id });
  };

  return (
    <div className="flex flex-wrap items-end gap-4">
      <Segmented
        legend={t("label")}
        value={view.kind}
        options={VIEW_KINDS.filter((kind) => viewOptions(instance, kind).length > 0).map(
          (kind) => ({ value: kind, label: t(kind) }),
        )}
        onChange={changeKind}
      />
      <div className="flex flex-col gap-1.5">
        <Label htmlFor={id} className="label-caps">
          {t(view.kind)}
        </Label>
        <Select value={view.id} onValueChange={(next) => onChange({ kind: view.kind, id: next })}>
          <SelectTrigger id={id} className="min-w-56">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {options.map((option) => (
              <SelectItem key={option.id} value={option.id}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </div>
  );
}
