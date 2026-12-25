"use client";

import { ArrowRight } from "lucide-react";
import { useTranslations } from "next-intl";

import type { Change, ChangePlacement, Instance } from "@/api/client";
import { namesOf } from "@/lib/timetable";
import { cn } from "@/lib/utils";
import { changeLabels, groupChanges, startTime, type ChangeLabel } from "@/lib/versions";

export type ChangesMode = "group" | "teacher";

/**
 * Changes between two versions, by group or by teacher: each session with what happened to
 * it and where it was / is. Names come from the newer version, else the older one (a
 * removed lesson).
 */
export function ChangesByAudience({
  changes,
  instance,
  previous,
  mode,
  only,
}: {
  changes: readonly Change[];
  instance: Instance;
  previous: Instance | undefined;
  mode: ChangesMode;
  /** One group or teacher only. */
  only?: string | null;
}) {
  const t = useTranslations("versions.diff");
  const names = namesOf(instance);
  const ids =
    mode === "group"
      ? mergeIds(instance.groups, previous?.groups)
      : mergeIds(instance.teachers, previous?.teachers);
  const entries = groupChanges(changes, only ? ids.filter((id) => id === only) : ids, (c) =>
    mode === "group" ? c.group_ids : c.teacher_ids,
  );
  if (entries.length === 0) return <p className="text-muted-foreground">{t("none")}</p>;
  return (
    <div className="flex flex-col gap-5">
      {entries.map(({ id, changes: own }) => (
        <section key={id} aria-labelledby={`changes-${mode}-${id}`} className="flex flex-col gap-2">
          <h3
            id={`changes-${mode}-${id}`}
            className="flex items-baseline gap-3 text-[17px] font-semibold"
          >
            {mode === "group" ? names.group(id) : names.teacher(id)}
            <span className="text-[13px] font-normal text-muted-foreground">
              {t("count", { n: own.length })}
            </span>
          </h3>
          <ul className="flex flex-col gap-2">
            {own.map((change) => (
              <ChangeItem
                key={`${change.lesson_id}:${change.before?.session_index ?? ""}:${change.after?.session_index ?? ""}`}
                change={change}
                instance={instance}
                previous={previous}
              />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function mergeIds(
  current: readonly { id: string }[],
  previous: readonly { id: string }[] | undefined,
): string[] {
  return [...new Set([...current.map((x) => x.id), ...(previous ?? []).map((x) => x.id)])];
}

const LABEL_STYLE: Record<ChangeLabel, string> = {
  added: "bg-primary text-primary-foreground",
  removed: "border border-danger text-danger",
  moved: "bg-surface-2 text-foreground",
  room: "bg-surface-2 text-foreground",
  teacher: "bg-surface-2 text-foreground",
};

export function ChangeItem({
  change,
  instance,
  previous,
}: {
  change: Change;
  instance: Instance;
  previous: Instance | undefined;
}) {
  const t = useTranslations("versions");
  const lesson =
    instance.lessons.find((l) => l.id === change.lesson_id) ??
    previous?.lessons.find((l) => l.id === change.lesson_id);
  const names = namesOf(instance);
  return (
    <li
      data-change={changeLabels(change).join(" ")}
      className="flex flex-col gap-2 rounded-md border border-border p-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">
          {t("edit.session", {
            subject: names.subject(change.subject_id),
            audience: lesson ? names.audience(lesson) : change.lesson_id,
          })}
        </span>
        {changeLabels(change).map((label) => (
          <span
            key={label}
            className={cn(
              "inline-flex h-6 items-center rounded-full px-2 text-[12px] font-semibold",
              LABEL_STYLE[label],
            )}
          >
            {t(`kinds.${label}`)}
          </span>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        {change.before && (
          <PlacementText
            placement={change.before}
            instance={previous ?? instance}
            label={t("diff.before")}
            struck={change.kind === "removed"}
          />
        )}
        {change.before && change.after && (
          <ArrowRight className="size-4 text-muted-foreground rtl:rotate-180" aria-hidden="true" />
        )}
        {change.after && (
          <PlacementText placement={change.after} instance={instance} label={t("diff.after")} />
        )}
      </div>
    </li>
  );
}

function PlacementText({
  placement,
  instance,
  label,
  struck = false,
}: {
  placement: ChangePlacement;
  instance: Instance;
  label: string;
  struck?: boolean;
}) {
  const t = useTranslations("versions.diff");
  const days = useTranslations("days");
  const names = namesOf(instance);
  const parts = [
    t("slot", { day: days(placement.day), time: startTime(instance, placement) }),
    placement.week ? t("week", { week: placement.week }) : null,
    names.room(placement.room_id),
    names.teacher(placement.teacher_id),
  ].filter(Boolean);
  return (
    <span className={cn("rounded bg-surface-2 px-2 py-1", struck && "line-through opacity-70")}>
      <span className="sr-only">{`${label} : `}</span>
      {parts.join(" · ")}
    </span>
  );
}
