"use client";

import { ShieldCheck } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useTranslations } from "next-intl";

import { perWeek } from "@/lib/rhythm";
import type { DisplayStatus } from "@/lib/runs";
import { cn } from "@/lib/utils";

/**
 * Status pill (docs/design.md): accent for Optimal, surface-2 in progress, danger on failure.
 * `celebrate`: the generation just proved optimality live; the badge pops (0.4 -> 1.15 -> 1)
 * and sends two halos.
 */
export function StatusPill({
  status,
  celebrate = false,
}: {
  status: DisplayStatus;
  celebrate?: boolean;
}) {
  const t = useTranslations("timetable.status");
  const reduce = useReducedMotion() ?? false;
  const pop = celebrate && status === "optimal" && !reduce;
  return (
    <motion.span
      data-status={status}
      data-celebrate={pop || undefined}
      initial={pop ? { scale: 0.4 } : false}
      animate={{ scale: pop ? [0.4, 1.15, 1] : 1 }}
      transition={{ duration: 0.5, ease: "easeOut", times: [0, 0.6, 1] }}
      className={cn(
        "relative inline-flex h-7 items-center rounded-full px-3 text-[13px] font-semibold",
        status === "optimal" && "bg-highlight text-highlight-ink",
        (status === "queued" || status === "running" || status === "cancelled") &&
          "bg-surface-2 text-foreground",
        status === "done" && "border border-border text-foreground",
        (status === "failed" || status === "infeasible" || status === "noSolution") &&
          "border border-danger text-danger",
      )}
    >
      {pop &&
        [0, 1].map((halo) => (
          <motion.span
            key={halo}
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 rounded-full border-2 border-highlight"
            initial={{ scale: 1, opacity: 0 }}
            animate={{ scale: 1.9, opacity: [0.7, 0] }}
            transition={{ duration: 1.6, delay: 0.5 + halo * 1.6, ease: "easeOut" }}
          />
        ))}
      {t(status)}
    </motion.span>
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
export function ScoreValue({
  value,
  weeks = 1,
}: {
  value: number | null | undefined;
  /** 2 for a two-week cycle: the objective covers A + B, the score shown is per week. */
  weeks?: number;
}) {
  const t = useTranslations("timetable.badges");
  return (
    <div className="flex flex-col" title={t(weeks > 1 ? "scorePerWeek" : "scoreHint")}>
      <span className="label-caps">{t("score")}</span>
      <output
        aria-label={t("score")}
        className="font-heading text-[44px] leading-none font-bold text-highlight tabular-nums"
      >
        {value === null || value === undefined ? "–" : perWeek(value, weeks)}
      </output>
    </div>
  );
}
