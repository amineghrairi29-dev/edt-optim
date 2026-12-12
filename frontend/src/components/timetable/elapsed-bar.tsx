"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

/**
 * Time spent over the chosen duration. It ticks locally between events and is set back on
 * the generation's own clock (`elapsed_s`) at each solution.
 */
export function ElapsedBar({
  limitS,
  elapsedS,
  startedAt,
  running,
}: {
  limitS: number;
  /** Last `elapsed_s` received, if any. */
  elapsedS: number | null;
  startedAt: string | null | undefined;
  running: boolean;
}) {
  const t = useTranslations("timetable.generate");
  const anchor = useRef<{ elapsed: number; at: number } | null>(null);
  const [ticked, setTicked] = useState<number | null>(null);

  useEffect(() => {
    if (elapsedS !== null) anchor.current = { elapsed: elapsedS, at: Date.now() };
  }, [elapsedS]);

  useEffect(() => {
    if (!running) return;
    // Started before any solution (or the page opened mid-run): count from the start.
    anchor.current ??= { elapsed: sinceStart(startedAt), at: Date.now() };
    const id = setInterval(() => {
      const a = anchor.current;
      if (a) setTicked(a.elapsed + (Date.now() - a.at) / 1000);
    }, 250);
    return () => clearInterval(id);
  }, [running, startedAt]);

  const raw = running ? Math.max(ticked ?? 0, elapsedS ?? 0) : (elapsedS ?? ticked ?? 0);
  const value = Math.min(limitS, Math.max(0, raw));
  const shown = Math.floor(value);
  const label = t("progress", { elapsed: shown, total: limitS });

  return (
    <div
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={limitS}
      aria-valuenow={shown}
      aria-label={label}
      className="flex flex-col gap-1.5"
    >
      <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2">
        <div
          className="h-full rounded-full bg-primary transition-[width] duration-300 ease-linear"
          style={{ width: `${(value / limitS) * 100}%` }}
        />
      </div>
      <span aria-hidden="true" className="text-[13px] text-muted-foreground tabular-nums">
        {label}
      </span>
    </div>
  );
}

function sinceStart(startedAt: string | null | undefined): number {
  if (!startedAt) return 0;
  const since = (Date.now() - Date.parse(startedAt)) / 1000;
  return Number.isFinite(since) ? Math.max(0, since) : 0;
}
