"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import type { TeacherLoad } from "@/api/client";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { ChartFrame } from "./chart-frame";

export const FIRST = 12; // teachers shown before "show all"

/** Heaviest first; equal loads by name. */
export function ranked(loads: readonly TeacherLoad[]): TeacherLoad[] {
  return [...loads].sort((a, b) => b.periods - a.periods || a.name.localeCompare(b.name));
}

/**
 * Each teacher's week as ranked horizontal bars (periods taught; one series, one hue, the
 * value at the bar's end). Days of presence and gaps are in the tooltip and the table.
 */
export function TeacherLoads({ loads }: { loads: readonly TeacherLoad[] }) {
  const t = useTranslations("dashboard.teachers");
  const format = useFormatter();
  const [all, setAll] = useState(false);
  const rows = ranked(loads);
  const max = Math.max(1, ...rows.map((r) => r.periods));
  const shown = all ? rows : rows.slice(0, FIRST);
  const n = (value: number) => format.number(value, { maximumFractionDigits: 1 });
  const describe = (r: TeacherLoad) =>
    t("bar", { name: r.name, periods: n(r.periods), days: n(r.days), gaps: n(r.gaps) });

  const table = (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("name")}</TableHead>
          <TableHead className="text-end">{t("periods")}</TableHead>
          <TableHead className="text-end">{t("days")}</TableHead>
          <TableHead className="text-end">{t("gaps")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.teacher_id}>
            <TableCell>
              <bdi>{r.name}</bdi>
            </TableCell>
            <TableCell className="text-end tabular-nums">{n(r.periods)}</TableCell>
            <TableCell className="text-end tabular-nums">{n(r.days)}</TableCell>
            <TableCell className="text-end tabular-nums">{n(r.gaps)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );

  return (
    <ChartFrame title={t("title")} description={t("description")} table={table}>
      <ol className="flex flex-col gap-1" aria-label={t("title")}>
        {shown.map((r) => (
          <li
            key={r.teacher_id}
            tabIndex={0}
            aria-label={describe(r)}
            data-teacher={r.teacher_id}
            className="group relative grid grid-cols-[minmax(8rem,14rem)_1fr] items-center gap-3 rounded-md px-1 py-1 outline-none hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="truncate text-[13px]">
              <bdi>{r.name}</bdi>
            </span>
            <span className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className="h-3 rounded-e-[4px] bg-highlight"
                style={{ width: `${(r.periods / max) * 100}%`, minWidth: r.periods > 0 ? 2 : 0 }}
              />
              <span className="text-[12px] text-muted-foreground tabular-nums">{n(r.periods)}</span>
            </span>
            <span
              role="tooltip"
              className="pointer-events-none absolute end-2 bottom-full z-10 hidden w-max max-w-72 rounded-md bg-popover px-2 py-1 text-[12px] text-popover-foreground shadow-md ring-1 ring-border group-hover:block group-focus-visible:block"
            >
              {describe(r)}
            </span>
          </li>
        ))}
      </ol>
      {rows.length > FIRST && (
        <Button variant="ghost" size="sm" className="self-start" onClick={() => setAll((v) => !v)}>
          {all ? t("fewer") : t("all", { count: rows.length })}
        </Button>
      )}
    </ChartFrame>
  );
}
