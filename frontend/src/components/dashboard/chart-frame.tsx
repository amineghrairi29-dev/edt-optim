"use client";

import { Table2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

/**
 * A chart card: title, short explanation, the chart, and a table view of the same values
 * (a tooltip never gates a value: docs/design.md, dataviz rules).
 */
export function ChartFrame({
  title,
  description,
  children,
  table,
}: {
  title: string;
  description: string;
  children: ReactNode;
  table: ReactNode;
}) {
  const t = useTranslations("dashboard");
  const [asTable, setAsTable] = useState(false);
  const id = useId();
  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-4 rounded-xl bg-surface p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex max-w-xl flex-col gap-1">
          <h2 id={`${id}-title`} className="text-[18px] font-semibold">
            {title}
          </h2>
          <p className="text-[13px] text-muted-foreground">{description}</p>
        </div>
        <Button
          variant="outline"
          size="sm"
          aria-pressed={asTable}
          onClick={() => setAsTable((v) => !v)}
        >
          <Table2 aria-hidden="true" />
          {t(asTable ? "showChart" : "showTable")}
        </Button>
      </div>
      {asTable ? table : children}
    </section>
  );
}

/** A fill for ``share`` (0..1): the highlight colour of the charter, faded toward black
 * (night theme) or white (day theme) for small shares: one hue, never mixed with the
 * surface's (blue and yellow would meet in grey). Zero is the surface itself. */
export function shade(share: number) {
  const s = Math.min(1, Math.max(0, share));
  if (s === 0) return "var(--color-surface)";
  const pct = Math.round(25 + 75 * s);
  return `color-mix(in oklab, var(--color-highlight) ${pct}%, var(--z-viz-floor))`;
}
