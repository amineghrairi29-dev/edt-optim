"use client";

import { useTranslations } from "next-intl";

import type { Criterion, Day, Instance, Penalty, ScoreReport as Report } from "@/api/client";
import { perWeek } from "@/lib/rhythm";
import { hhmm, namesOf, sessionKey, type View } from "@/lib/timetable";
import { cn } from "@/lib/utils";

import { useWeekLetter, type Highlight } from "./timetable-grid";

const WEEK: readonly Day[] = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"];

/** What a penalty points at: its sessions, its free slot (gaps), and the view showing them. */
export function penaltyTarget(
  penalty: Penalty,
  instance: Instance,
): { highlight: Highlight; view: View | null } {
  const sessions = new Set(
    (penalty.sessions ?? []).map((s) => sessionKey(s.lesson_id, s.session_index)),
  );
  const gap = penalty.criterion === "GROUP_GAP" || penalty.criterion === "TEACHER_GAP";
  const slot =
    gap && penalty.day && penalty.period !== null && penalty.period !== undefined
      ? { day: penalty.day, period: penalty.period }
      : undefined;
  const lessonGroup = penalty.lesson_id
    ? instance.lessons.find((l) => l.id === penalty.lesson_id)?.group_id
    : undefined;
  const view: View | null = penalty.teacher_id
    ? { kind: "teacher", id: penalty.teacher_id }
    : penalty.group_id
      ? { kind: "group", id: penalty.group_id }
      : lessonGroup
        ? { kind: "group", id: lessonGroup }
        : null;
  return { highlight: { sessions, slot }, view };
}

/**
 * Score detail: each criterion (weight × count = penalty), then its penalties. Clicking a
 * penalty shows the view of its teacher or group and points out the sessions concerned.
 */
export function ScoreReport({
  report,
  instance,
  selected,
  onSelect,
}: {
  report: Report;
  instance: Instance;
  /** Index of the selected penalty in `report.penalties`, if any. */
  selected: number | null;
  onSelect: (index: number | null) => void;
}) {
  const t = useTranslations("timetable.report");
  const text = usePenaltyText(instance);
  const twoWeeks = (report.weeks ?? 1) > 1;
  const byCriterion = new Map<Criterion, number[]>();
  report.penalties.forEach((p, index) =>
    byCriterion.set(p.criterion, [...(byCriterion.get(p.criterion) ?? []), index]),
  );

  return (
    <section
      aria-labelledby="score-report-title"
      className="flex flex-col gap-4 rounded-xl bg-surface p-5"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="score-report-title" className="text-[20px] font-bold">
          {t("title")}
        </h2>
        <span className="font-semibold text-primary tabular-nums">
          {twoWeeks
            ? t("perWeek", { total: perWeek(report.total, report.weeks) })
            : t("total", { total: report.total })}
        </span>
      </div>
      {twoWeeks && (
        <p className="-mt-2 text-[13px] text-muted-foreground tabular-nums">
          {t("weeksDetail", { a: weekTotal(report, "count_a"), b: weekTotal(report, "count_b") })}
        </p>
      )}
      {report.penalties.length === 0 ? (
        <p className="text-muted-foreground">{t("none")}</p>
      ) : (
        <p className="text-[13px] text-muted-foreground">{t("highlightHint")}</p>
      )}
      <ul className="flex flex-col gap-2">
        {report.criteria.map((c) => {
          const indices = byCriterion.get(c.criterion) ?? [];
          return (
            <li key={c.criterion}>
              <details
                open={indices.includes(selected ?? -1) || undefined}
                className="group rounded-md border border-border"
              >
                <summary className="flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-[15px] marker:text-muted-foreground">
                  <span className="font-semibold">{t(`criteria.${c.criterion}`)}</span>
                  <span
                    dir="ltr"
                    className="shrink-0 text-[13px] whitespace-nowrap text-muted-foreground tabular-nums"
                  >
                    {t("criterion", { weight: c.weight, count: c.count, penalty: c.penalty })}
                    {twoWeeks && (
                      <span className="ms-2">
                        {t("criterionWeeks", { a: c.count_a ?? 0, b: c.count_b ?? 0 })}
                      </span>
                    )}
                  </span>
                </summary>
                {indices.length > 0 && (
                  <ul
                    aria-label={t(`criteria.${c.criterion}`)}
                    className="flex max-h-64 flex-col gap-1 overflow-y-auto px-2 pb-2"
                  >
                    {indices.map((index) => {
                      const penalty = report.penalties[index];
                      if (!penalty) return null;
                      const pressed = selected === index;
                      return (
                        <li key={index}>
                          <button
                            type="button"
                            aria-pressed={pressed}
                            onClick={() => onSelect(pressed ? null : index)}
                            className={cn(
                              "w-full rounded-md px-2 py-1.5 text-start text-[13px] hover:bg-surface-2",
                              pressed && "bg-primary/15 font-semibold text-foreground",
                            )}
                          >
                            {text(penalty)}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </details>
            </li>
          );
        })}
      </ul>
      {selected !== null && (
        <button
          type="button"
          onClick={() => onSelect(null)}
          className="self-start text-[13px] text-primary underline-offset-4 hover:underline"
        >
          {t("clear")}
        </button>
      )}
    </section>
  );
}

/** Penalty points of one week of a two-week cycle. */
function weekTotal(report: Report, count: "count_a" | "count_b") {
  return report.criteria.reduce((sum, c) => sum + c.weight * (c[count] ?? 0), 0);
}

/** A penalty in the interface's language, from its structured fields (not the API message). */
function usePenaltyText(instance: Instance) {
  const t = useTranslations("timetable.report.penalty");
  const tr = useTranslations("rhythm");
  const letter = useWeekLetter();
  const days = useTranslations("days");
  const names = namesOf(instance);
  return (p: Penalty) => {
    const day = p.day ? days(p.day) : "";
    const period =
      p.period !== null && p.period !== undefined ? instance.grid.periods[p.period] : undefined;
    const time = period ? hhmm(period.start) : "";
    const teacher = p.teacher_id ? names.teacher(p.teacher_id) : "";
    // A gap of a subgroup names the subgroup.
    const group = p.subgroup_id
      ? names.audience({ subgroup_id: p.subgroup_id })
      : p.group_id
        ? names.group(p.group_id)
        : "";
    const lesson = instance.lessons.find((l) => l.id === p.lesson_id);
    const lessonName = lesson
      ? `${names.subject(lesson.subject_id)} (${names.audience(lesson)})`
      : (p.lesson_id ?? "");
    const next = p.day ? WEEK[WEEK.indexOf(p.day) + 1] : undefined;
    const week = p.week ? ` (${tr("weekLong", { week: letter(p.week) })})` : "";
    return `${t(p.criterion, {
      day,
      time,
      teacher,
      group,
      lesson: lessonName,
      nextDay: next ? days(next) : "",
    })}${week}`;
  };
}
