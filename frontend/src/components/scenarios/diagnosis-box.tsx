"use client";

import { SearchX } from "lucide-react";
import { useTranslations } from "next-intl";

import type { Cause, Diagnosis } from "@/api/client";
import type { Names } from "@/lib/timetable";

/** The cause's subject by name; a room kind is the admin's own word. */
function subject(cause: Cause, names: Names | undefined): string {
  if (!names) return cause.id;
  switch (cause.entity) {
    case "lesson":
      return names.lesson(cause.id);
    case "teacher":
      return names.teacher(cause.id);
    case "group":
    case "subgroup":
    case "section":
      return names.audienceById(cause.id);
    default:
      return cause.id;
  }
}

/**
 * Why no timetable exists, in plain words (solver.diagnosis, no LLM): sure counts, and for
 * a scenario the changes that make it impossible. ``changeText`` names a scenario's change
 * by its position; ``names`` (the instance solved) names lessons, teachers and classes.
 * When time ran out, it never says "impossible".
 */
export function DiagnosisBox({
  diagnosis,
  changeText,
  names,
}: {
  diagnosis: Diagnosis;
  changeText?: (index: number) => string;
  names?: Names;
}) {
  const t = useTranslations("diagnosis");
  // Numbers, not strings: the messages pick their plural form (FR "1 jour", AR six forms).
  const n = (value: number) => Math.round(value * 10) / 10;
  const text = (cause: Cause) =>
    t(`causes.${cause.code}`, {
      id: subject(cause, names),
      needed: n(cause.needed),
      available: n(cause.available),
    });

  return (
    <section
      aria-labelledby="diagnosis-title"
      data-diagnosis
      className="flex flex-col gap-3 rounded-md border border-danger/60 bg-danger/15 p-4"
    >
      <h3 id="diagnosis-title" className="flex items-center gap-2 font-semibold">
        <SearchX className="size-4" aria-hidden="true" />
        {t(diagnosis.proved ? "proved" : "notFound")}
      </h3>
      {diagnosis.causes.length === 0 ? (
        <p className="text-[13px]">{t("unknown")}</p>
      ) : (
        <ul className="flex flex-col gap-2 text-[13px]">
          {diagnosis.causes.map((cause, i) => (
            <li key={i} data-cause={cause.code}>
              {cause.code === "changes" ? (
                <>
                  <span>{t(cause.together ? "causes.together" : "causes.changes")}</span>
                  <ul className="list-disc ps-5">
                    {(cause.changes ?? []).map((index) => (
                      <li key={index}>
                        <bdi>{changeText ? changeText(index) : t("change", { n: index + 1 })}</bdi>
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <bdi>{text(cause)}</bdi>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
