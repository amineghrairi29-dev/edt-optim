"use client";

import { useMutation } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import type { ApiProblem, Day, TimeGrid, TimeSlot } from "@/api/client";
import { settings } from "@/api/endpoints";
import { useInvalidateEstablishment } from "@/api/queries";
import { hhmm, SlotGrid } from "@/components/slot-grid";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { rowIndexOf } from "@/lib/problems";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

const ALL_DAYS: Day[] = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

type PeriodRow = { start: string; end: string; starts_block: boolean };

/** A starting point when the establishment has no grid yet: nothing is saved until "Enregistrer". */
const SUGGESTED: TimeGrid = {
  days: ["MON", "TUE", "WED", "THU", "FRI", "SAT"],
  periods: [
    { start: "08:30", end: "10:00", starts_block: true },
    { start: "10:15", end: "11:45", starts_block: false },
    { start: "14:00", end: "15:30", starts_block: true },
    { start: "15:45", end: "17:15", starts_block: false },
  ],
  closed: [],
};

export function GridEditor({
  establishmentId: e,
  grid,
}: {
  establishmentId: string;
  grid: TimeGrid | null;
}) {
  const t = useTranslations("settings");
  const td = useTranslations("days");
  const tc = useTranslations("common");
  const te = useTranslations("errors");
  const text = useErrorText();
  const formId = useId();
  const invalidate = useInvalidateEstablishment(e);
  const initial = grid ?? SUGGESTED;
  const [days, setDays] = useState<Day[]>([...initial.days]);
  const [periods, setPeriods] = useState<PeriodRow[]>(
    initial.periods.map((p) => ({
      start: hhmm(p.start),
      end: hhmm(p.end),
      starts_block: Boolean(p.starts_block),
    })),
  );
  const [closed, setClosed] = useState<TimeSlot[]>([...(initial.closed ?? [])]);

  const save = useMutation<TimeGrid, ApiProblem, TimeGrid>({
    mutationFn: (body) => settings.putGrid(e, body),
    onSuccess: async () => {
      toast.success(tc("saved"));
      await invalidate();
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    save.mutate({
      days: ALL_DAYS.filter((d) => days.includes(d)),
      periods,
      // Slots of a day or a period removed meanwhile are dropped, not refused.
      closed: closed.filter((s) => days.includes(s.day) && s.period < periods.length),
    });
  };

  const items = save.error?.problem.errors ?? [];
  const periodErrors = (index: number) => items.filter((i) => rowIndexOf(i, "periods") === index);
  const dayErrors = items.filter((i) => i.loc?.[0] === "days");
  const otherErrors = items.filter(
    (i) => rowIndexOf(i, "periods") === undefined && i.loc?.[0] !== "days",
  );

  const update = (index: number, patch: Partial<PeriodRow>) =>
    setPeriods((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));

  return (
    <form onSubmit={submit} className="flex flex-col gap-6" aria-labelledby={`${formId}-title`}>
      <div>
        <h2 id={`${formId}-title`} className="text-[20px] font-bold">
          {t("grid")}
        </h2>
        <p className="text-[13px] text-muted-foreground">{t("gridIntro")}</p>
        {!grid && <p className="mt-2 text-[13px] text-primary">{t("noGrid")}</p>}
      </div>

      {(otherErrors.length > 0 || (save.isError && items.length === 0)) && (
        <div role="alert" className="rounded-md border border-danger bg-danger/15 p-3 text-[13px]">
          {items.length === 0
            ? save.error?.problem.detail
            : otherErrors.map((item, i) => <p key={i}>{text.message(item)}</p>)}
        </div>
      )}

      <fieldset className="flex flex-col gap-2">
        <legend className="label-caps mb-2">{t("days")}</legend>
        <div className="flex flex-wrap gap-4">
          {ALL_DAYS.map((day) => {
            const id = `${formId}-day-${day}`;
            return (
              <div key={day} className="flex items-center gap-2">
                <Checkbox
                  id={id}
                  checked={days.includes(day)}
                  onCheckedChange={(checked) =>
                    setDays((current) =>
                      checked ? [...current, day] : current.filter((d) => d !== day),
                    )
                  }
                />
                <Label htmlFor={id}>{td(day)}</Label>
              </div>
            );
          })}
        </div>
        {dayErrors.map((item, i) => (
          <p key={i} className="text-[13px] text-danger">
            {text.message(item)}
          </p>
        ))}
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="label-caps mb-2">{t("periods")}</legend>
        <ol className="flex flex-col gap-2">
          {periods.map((period, index) => {
            const errors = periodErrors(index);
            const base = `${formId}-p${index}`;
            return (
              <li
                key={index}
                data-invalid={errors.length > 0 || undefined}
                className={cn(
                  "flex flex-wrap items-end gap-3 rounded-md border border-border bg-surface p-3",
                  errors.length > 0 && "border-danger bg-danger/15",
                  period.starts_block && index > 0 && "mt-3",
                )}
              >
                <span className="label-caps w-24 self-center">{t("period", { n: index + 1 })}</span>
                <div className="flex flex-col gap-1">
                  <Label htmlFor={`${base}-start`}>{t("start")}</Label>
                  <Input
                    id={`${base}-start`}
                    type="time"
                    required
                    value={period.start}
                    onChange={(ev) => update(index, { start: ev.target.value })}
                    className="w-36"
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <Label htmlFor={`${base}-end`}>{t("end")}</Label>
                  <Input
                    id={`${base}-end`}
                    type="time"
                    required
                    value={period.end}
                    onChange={(ev) => update(index, { end: ev.target.value })}
                    className="w-36"
                  />
                </div>
                <div className="flex h-10 items-center gap-2">
                  <Checkbox
                    id={`${base}-block`}
                    checked={period.starts_block}
                    onCheckedChange={(checked) => update(index, { starts_block: checked === true })}
                  />
                  <Label htmlFor={`${base}-block`}>{t("startsBlock")}</Label>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="ms-auto"
                  aria-label={t("removePeriod", { n: index + 1 })}
                  onClick={() => setPeriods((rows) => rows.filter((_, i) => i !== index))}
                >
                  <X aria-hidden="true" />
                </Button>
                {errors.length > 0 && (
                  <ul className="w-full text-[13px] text-danger">
                    {errors.map((item, i) => {
                      const field = text.field(item);
                      return (
                        <li key={i}>
                          {field
                            ? te("fieldMessage", { field, message: text.message(item) })
                            : text.message(item)}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </li>
            );
          })}
        </ol>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() =>
            setPeriods((rows) => [...rows, { start: "", end: "", starts_block: rows.length === 0 }])
          }
        >
          <Plus aria-hidden="true" />
          {t("addPeriod")}
        </Button>
      </fieldset>

      {days.length > 0 && periods.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend id={`${formId}-closed`} className="label-caps mb-2">
            {t("closed")}
          </legend>
          <p id={`${formId}-closed-intro`} className="text-[13px] text-muted-foreground">
            {t("closedIntro")}
          </p>
          <SlotGrid
            grid={{ days: ALL_DAYS.filter((d) => days.includes(d)), periods, closed: [] }}
            states={["unavailable"]}
            value={{ unavailable: closed }}
            onChange={(value) => setClosed(value.unavailable ?? [])}
            labelledBy={`${formId}-closed`}
            describedBy={`${formId}-closed-intro`}
          />
        </fieldset>
      )}

      <Button type="submit" disabled={save.isPending} className="self-start">
        {tc("save")}
      </Button>
    </form>
  );
}
