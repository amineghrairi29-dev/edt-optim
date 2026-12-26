"use client";

import { Ban } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import type { Day, SlotUse, TimeGrid } from "@/api/client";
import { hhmm } from "@/components/slot-grid";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

import { ChartFrame, shade } from "./chart-frame";

/** Share of the open rooms used in a slot (null: closed, no room open). */
export function share(use: SlotUse): number | null {
  return use.open === 0 ? null : use.used / use.open;
}

/**
 * Rooms used per slot of the week: days in columns, periods in rows, the darker the fuller
 * (sequential, one hue). Each cell gives its numbers on hover and keyboard focus; the table
 * view gives them all.
 */
export function RoomHeatmap({ uses, grid }: { uses: readonly SlotUse[]; grid?: TimeGrid }) {
  const t = useTranslations("dashboard.rooms");
  const daysShort = useTranslations("daysShort");
  const days = useTranslations("days");
  const format = useFormatter();
  const order: Day[] = [...new Set(uses.map((u) => u.day))];
  const periods = Math.max(0, ...uses.map((u) => u.period + 1));
  const at = new Map(uses.map((u) => [`${u.day}:${u.period}`, u]));
  const percent = (value: number) => format.number(value, { style: "percent" });
  const period = (p: number) => {
    const slot = grid?.periods[p];
    return slot ? `${hhmm(slot.start)}–${hhmm(slot.end)}` : t("period", { n: p + 1 });
  };
  const describe = (u: SlotUse) => {
    const value = share(u);
    return value === null
      ? t("closed")
      : t("cell", { used: format.number(u.used), open: u.open, share: percent(value) });
  };

  const table = (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("day")}</TableHead>
          <TableHead>{t("slot")}</TableHead>
          <TableHead className="text-end">{t("used")}</TableHead>
          <TableHead className="text-end">{t("open")}</TableHead>
          <TableHead className="text-end">{t("share")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {uses.map((u) => {
          const value = share(u);
          return (
            <TableRow key={`${u.day}:${u.period}`}>
              <TableCell>{days(u.day)}</TableCell>
              <TableCell className="tabular-nums">{period(u.period)}</TableCell>
              <TableCell className="text-end tabular-nums">{format.number(u.used)}</TableCell>
              <TableCell className="text-end tabular-nums">{u.open}</TableCell>
              <TableCell className="text-end tabular-nums">
                {value === null ? t("closed") : percent(value)}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );

  return (
    <ChartFrame title={t("title")} description={t("description")} table={table}>
      <div className="overflow-x-auto">
        <div
          role="grid"
          aria-label={t("title")}
          className="grid min-w-max gap-0.5"
          style={{ gridTemplateColumns: `auto repeat(${order.length}, minmax(3.5rem, 1fr))` }}
        >
          <div role="row" className="contents">
            <span role="columnheader" />
            {order.map((day) => (
              <span
                key={day}
                role="columnheader"
                className="pb-1 text-center text-[12px] text-muted-foreground"
              >
                <abbr title={days(day)} className="no-underline">
                  {daysShort(day)}
                </abbr>
              </span>
            ))}
          </div>
          {Array.from({ length: periods }, (_, p) => (
            <div role="row" key={p} className="contents">
              <span
                role="rowheader"
                className="pe-3 text-[12px] leading-10 text-muted-foreground tabular-nums"
              >
                {period(p)}
              </span>
              {order.map((day) => {
                const use = at.get(`${day}:${p}`);
                if (!use) return <span key={day} role="gridcell" />;
                const value = share(use);
                const label = `${days(day)} ${period(p)} : ${describe(use)}`;
                return (
                  <span
                    key={day}
                    role="gridcell"
                    tabIndex={0}
                    aria-label={label}
                    data-share={value ?? "closed"}
                    className="group relative flex h-10 items-center justify-center rounded-[4px] ring-1 ring-border/40 outline-none hover:ring-2 hover:ring-foreground focus-visible:ring-2 focus-visible:ring-ring"
                    style={{ background: value === null ? undefined : shade(value) }}
                  >
                    {value === null && (
                      <Ban className="size-3.5 text-muted-foreground" aria-hidden="true" />
                    )}
                    <span
                      role="tooltip"
                      className="pointer-events-none absolute bottom-full z-10 mb-1 hidden w-max max-w-56 rounded-md bg-popover px-2 py-1 text-[12px] text-popover-foreground shadow-md ring-1 ring-border group-hover:block group-focus-visible:block"
                    >
                      {label}
                    </span>
                  </span>
                );
              })}
            </div>
          ))}
        </div>
      </div>
      <Legend low={percent(0)} high={percent(1)} closed={t("closed")} label={t("legend")} />
    </ChartFrame>
  );
}

function Legend({
  low,
  high,
  closed,
  label,
}: {
  low: string;
  high: string;
  closed: string;
  label: string;
}) {
  return (
    <div className="flex flex-wrap items-center gap-4 text-[12px] text-muted-foreground">
      <span className="flex items-center gap-2">
        <span>{label}</span>
        <span className="tabular-nums">{low}</span>
        <span
          aria-hidden="true"
          className="h-2 w-32 rounded-full ring-1 ring-border/40 rtl:-scale-x-100"
          style={{ background: `linear-gradient(to right, ${shade(0.01)}, ${shade(1)})` }}
        />
        <span className="tabular-nums">{high}</span>
      </span>
      <span className="flex items-center gap-1">
        <Ban className="size-3.5" aria-hidden="true" />
        {closed}
      </span>
    </div>
  );
}
