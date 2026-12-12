"use client";

import { Ban, Minus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState, type KeyboardEvent } from "react";
import { Direction } from "radix-ui";

import type { Day, TimeGrid, TimeSlot } from "@/api/client";
import { cn } from "@/lib/utils";

/** Non-free states a slot can take, in click order (free comes back after the last one). */
export type SlotState = "unavailable" | "avoid";
export type SlotValue = Partial<Record<SlotState, TimeSlot[]>>;

const key = (day: Day, period: number) => `${day}:${period}`;

export function hhmm(time: string) {
  return time.slice(0, 5);
}

function stateAt(value: SlotValue, states: readonly SlotState[], day: Day, period: number) {
  return states.find((s) => value[s]?.some((slot) => slot.day === day && slot.period === period));
}

/** Next state of a slot: free -> states[0] -> states[1] -> ... -> free. */
export function cycle(
  value: SlotValue,
  states: readonly SlotState[],
  day: Day,
  period: number,
): SlotValue {
  const current = stateAt(value, states, day, period);
  const next = current === undefined ? states[0] : states[states.indexOf(current) + 1];
  const result: SlotValue = {};
  for (const s of states) {
    const kept = (value[s] ?? []).filter((slot) => !(slot.day === day && slot.period === period));
    result[s] = s === next ? [...kept, { day, period }] : kept;
  }
  return result;
}

interface SlotGridProps {
  grid: TimeGrid;
  /** ["unavailable"] for rooms and groups; ["unavailable", "avoid"] for teachers. */
  states: readonly SlotState[];
  value: SlotValue;
  onChange: (value: SlotValue) => void;
  /** id of the element that labels the grid. */
  labelledBy: string;
  describedBy?: string;
  invalid?: boolean;
}

/**
 * Clickable mini-grid of the week: days in columns, periods in rows. Each slot is a real
 * button; arrow keys move between slots (one tab stop for the whole grid). A state is never
 * shown by colour alone: unavailable has a "no" icon, avoid has a dash.
 */
export function SlotGrid({
  grid,
  states,
  value,
  onChange,
  labelledBy,
  describedBy,
  invalid,
}: SlotGridProps) {
  const t = useTranslations("slots");
  const days = useTranslations("days");
  const daysShort = useTranslations("daysShort");
  const rtl = Direction.useDirection() === "rtl";
  const [focus, setFocus] = useState({ row: 0, col: 0 });
  const refs = useRef(new Map<string, HTMLButtonElement>());

  const move = (event: KeyboardEvent, row: number, col: number) => {
    const step: Record<string, [number, number]> = {
      ArrowUp: [-1, 0],
      ArrowDown: [1, 0],
      ArrowLeft: [0, rtl ? 1 : -1],
      ArrowRight: [0, rtl ? -1 : 1],
    };
    let target: [number, number] | undefined;
    if (event.key in step) {
      const [dr, dc] = step[event.key]!;
      target = [row + dr, col + dc];
    } else if (event.key === "Home") target = [row, 0];
    else if (event.key === "End") target = [row, grid.days.length - 1];
    if (!target) return;
    event.preventDefault();
    const r = Math.min(Math.max(target[0], 0), grid.periods.length - 1);
    const c = Math.min(Math.max(target[1], 0), grid.days.length - 1);
    setFocus({ row: r, col: c });
    refs.current.get(key(grid.days[c]!, r))?.focus();
  };

  return (
    <div className={cn("overflow-x-auto rounded-xl", invalid && "ring-2 ring-danger")}>
      <table
        role="grid"
        aria-labelledby={labelledBy}
        aria-describedby={describedBy}
        className="border-separate border-spacing-1"
      >
        <thead>
          <tr>
            <td />
            {grid.days.map((day) => (
              <th key={day} scope="col" className="label-caps px-1 text-center">
                <abbr title={days(day)} className="no-underline">
                  {daysShort(day)}
                </abbr>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {grid.periods.map((period, row) => (
            <tr key={row} className={cn(period.starts_block && row > 0 && "[&>*]:pt-3")}>
              <th
                scope="row"
                className="pe-2 text-end text-[12px] font-normal whitespace-nowrap text-muted-foreground tabular-nums"
              >
                {hhmm(period.start)}
              </th>
              {grid.days.map((day, col) => {
                const state = stateAt(value, states, day, row);
                const label = t("cell", {
                  day: days(day),
                  start: hhmm(period.start),
                  end: hhmm(period.end),
                  state: t(state ?? "free"),
                });
                return (
                  <td key={day} className="p-0">
                    <button
                      type="button"
                      ref={(el) => {
                        if (el) refs.current.set(key(day, row), el);
                        else refs.current.delete(key(day, row));
                      }}
                      tabIndex={focus.row === row && focus.col === col ? 0 : -1}
                      aria-label={label}
                      title={label}
                      data-state={state ?? "free"}
                      onClick={() => {
                        setFocus({ row, col });
                        onChange(cycle(value, states, day, row));
                      }}
                      onKeyDown={(event) => move(event, row, col)}
                      className={cn(
                        "flex h-8 w-11 items-center justify-center rounded-md border transition-colors",
                        state === undefined &&
                          "border-dashed border-border text-transparent hover:bg-surface-2",
                        state === "unavailable" && "border-danger bg-danger/15 text-danger",
                        state === "avoid" && "border-primary bg-primary/15 text-primary",
                      )}
                    >
                      {state === "unavailable" && <Ban className="size-4" aria-hidden="true" />}
                      {state === "avoid" && <Minus className="size-4" aria-hidden="true" />}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
