"use client";

import { ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";

import type { DisplayStatus } from "@/lib/runs";
import { cn } from "@/lib/utils";

/** Status pill (docs/design.md): accent for Optimal, surface-2 in progress, danger on failure. */
export function StatusPill({ status }: { status: DisplayStatus }) {
  const t = useTranslations("timetable.status");
  return (
    <span
      data-status={status}
      className={cn(
        "inline-flex h-7 items-center rounded-full px-3 text-[13px] font-semibold",
        status === "optimal" && "bg-primary text-primary-foreground",
        (status === "queued" || status === "running" || status === "cancelled") &&
          "bg-surface-2 text-foreground",
        status === "done" && "border border-border text-foreground",
        (status === "failed" || status === "infeasible" || status === "noSolution") &&
          "border border-danger text-danger",
      )}
    >
      {t(status)}
    </span>
  );
}

/** Only for a stored timetable: the worker checks every result with the independent verifier. */
export function VerifiedBadge() {
  const t = useTranslations("timetable.badges");
  return (
    <span className="inline-flex h-7 items-center gap-1.5 rounded-full border border-success/60 px-3 text-[13px] font-semibold text-success">
      <ShieldCheck aria-hidden="true" className="size-4" />
      {t("verified")}
    </span>
  );
}

/** The score as found: a new value with each solution, never a counter running up to it. */
export function ScoreValue({ value }: { value: number | null | undefined }) {
  const t = useTranslations("timetable.badges");
  return (
    <div className="flex flex-col" title={t("scoreHint")}>
      <span className="label-caps">{t("score")}</span>
      <output
        aria-label={t("score")}
        className="font-heading text-[44px] leading-none font-bold text-primary tabular-nums"
      >
        {value ?? "–"}
      </output>
    </div>
  );
}
