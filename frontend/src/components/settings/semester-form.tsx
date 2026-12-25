"use client";

import { useMutation } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import type { ApiProblem, Rhythm, SemesterSettings } from "@/api/client";
import { settings } from "@/api/endpoints";
import { useInvalidateEstablishment } from "@/api/queries";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatHours, formatRhythm, parseHours, parseRhythm, sessionsOf } from "@/lib/rhythm";
import { useErrorText } from "@/lib/use-error-text";

type Line = { volume: string; rhythm: string; toConfirm: boolean };

const lineOf = (r: Rhythm): Line => ({
  volume: formatHours(r.volume_h),
  rhythm: formatRhythm(sessionsOf(r)),
  toConfirm: r.to_confirm ?? false,
});

/**
 * The semester: its first day (which real week is week A), its length, and the rhythm table
 * turning a lesson's volume into sessions. Lines computed rather than observed are marked
 * « calculé, à confirmer ».
 */
export function SemesterForm({
  establishmentId: e,
  semester,
  defaults,
}: {
  establishmentId: string;
  semester: SemesterSettings;
  /** The built-in table, for "back to the default table". */
  defaults: readonly Rhythm[];
}) {
  const t = useTranslations("settings");
  const tc = useTranslations("common");
  const text = useErrorText();
  const formId = useId();
  const invalidate = useInvalidateEstablishment(e);
  const [start, setStart] = useState(semester.start ?? "");
  const [weeks, setWeeks] = useState(String(semester.weeks ?? 14));
  const [periodHours, setPeriodHours] = useState(formatHours(semester.period_hours ?? 1.5));
  const [lines, setLines] = useState<Line[]>(() => (semester.rhythms ?? []).map(lineOf));
  const [invalid, setInvalid] = useState<Set<number>>(new Set());
  const save = useMutation<SemesterSettings, ApiProblem, SemesterSettings>({
    mutationFn: (body) => settings.putSemester(e, body),
    onSuccess: async () => {
      toast.success(tc("saved"));
      await invalidate();
    },
  });
  const problems = save.error?.problem.errors ?? [];

  const setLine = (index: number, change: Partial<Line>) =>
    setLines((current) => current.map((line, i) => (i === index ? { ...line, ...change } : line)));

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const wrong = new Set(lines.flatMap((line, i) => (parseRhythm(line.rhythm) ? [] : [i])));
    setInvalid(wrong);
    if (wrong.size) return;
    save.mutate({
      start: start || null,
      weeks: Number(weeks),
      period_hours: parseHours(periodHours),
      rhythms: lines.map((line) => {
        const sessions = parseRhythm(line.rhythm)!;
        return {
          volume_h: parseHours(line.volume),
          sessions_per_week: sessions.weekly,
          fortnightly_sessions: sessions.fortnightly,
          to_confirm: line.toConfirm,
        };
      }),
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" aria-labelledby={`${formId}-title`}>
      <div>
        <h2 id={`${formId}-title`} className="text-[20px] font-bold">
          {t("semester")}
        </h2>
        <p className="text-[13px] text-muted-foreground">{t("semesterIntro")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${formId}-start`}>{t("semesterStart")}</Label>
          <Input
            id={`${formId}-start`}
            type="date"
            value={start}
            onChange={(ev) => setStart(ev.target.value)}
            className="w-44"
            aria-describedby={`${formId}-start-hint`}
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${formId}-weeks`}>{t("semesterWeeks")}</Label>
          <Input
            id={`${formId}-weeks`}
            type="number"
            min={1}
            step={1}
            required
            value={weeks}
            onChange={(ev) => setWeeks(ev.target.value)}
            className="w-24"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${formId}-period`}>{t("periodHours")}</Label>
          <Input
            id={`${formId}-period`}
            inputMode="decimal"
            required
            value={periodHours}
            onChange={(ev) => setPeriodHours(ev.target.value)}
            className="w-24"
          />
        </div>
      </div>
      <p id={`${formId}-start-hint`} className="-mt-2 text-[13px] text-muted-foreground">
        {t("semesterStartHint")}
      </p>

      <table className="w-full max-w-xl text-[14px]">
        <thead>
          <tr className="text-start text-muted-foreground">
            <th className="pb-1 text-start font-semibold">{t("rhythmVolume")}</th>
            <th className="pb-1 text-start font-semibold">{t("rhythmSessions")}</th>
            <th className="pb-1 text-start font-semibold">{t("rhythmToConfirm")}</th>
            <th className="pb-1" />
          </tr>
        </thead>
        <tbody>
          {lines.map((line, i) => {
            const label = t("rhythmLabel", { n: i + 1 });
            const rhythmError = invalid.has(i);
            return (
              <tr key={i} aria-label={label}>
                <td className="py-1 pe-2">
                  <Input
                    aria-label={`${label} · ${t("rhythmVolume")}`}
                    inputMode="decimal"
                    required
                    value={line.volume}
                    onChange={(ev) => setLine(i, { volume: ev.target.value })}
                    className="w-24"
                    dir="ltr"
                  />
                </td>
                <td className="py-1 pe-2">
                  <Input
                    aria-label={`${label} · ${t("rhythmSessions")}`}
                    required
                    value={line.rhythm}
                    onChange={(ev) => setLine(i, { rhythm: ev.target.value })}
                    className="w-24"
                    dir="ltr"
                    aria-invalid={rhythmError || undefined}
                    title={rhythmError ? t("rhythmInvalid") : undefined}
                  />
                </td>
                <td className="py-1 pe-2">
                  <span className="flex items-center gap-2">
                    <Checkbox
                      aria-label={`${label} · ${t("rhythmToConfirm")}`}
                      checked={line.toConfirm}
                      onCheckedChange={(checked) => setLine(i, { toConfirm: checked === true })}
                    />
                    {line.toConfirm && (
                      <span className="rounded-sm bg-highlight px-1.5 text-[12px] font-semibold text-highlight-ink">
                        {t("rhythmComputed")}
                      </span>
                    )}
                  </span>
                </td>
                <td className="py-1 text-end">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={t("rhythmRemove", { volume: line.volume })}
                    onClick={() => setLines((current) => current.filter((_, j) => j !== i))}
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {invalid.size > 0 && (
        <p role="alert" className="text-[13px] text-danger">
          {t("rhythmInvalid")}
        </p>
      )}
      {problems.length > 0 && (
        <ul role="alert" className="list-disc ps-5 text-[13px] text-danger">
          {problems.map((item, i) => (
            <li key={i}>{text.message(item)}</li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            setLines((current) => [...current, { volume: "", rhythm: "1", toConfirm: false }])
          }
        >
          <Plus aria-hidden="true" className="size-4" />
          {t("rhythmAdd")}
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setLines(defaults.map(lineOf));
            setInvalid(new Set());
          }}
        >
          {t("rhythmReset")}
        </Button>
        <Button type="submit" disabled={save.isPending}>
          {tc("save")}
        </Button>
      </div>
    </form>
  );
}
