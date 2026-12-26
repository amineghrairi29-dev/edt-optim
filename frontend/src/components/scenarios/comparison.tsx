"use client";

import { ArrowDown, ArrowUp, Equal, Minus } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";

import type { IndicatorDelta, ScenarioComparison } from "@/api/client";
import { isIndicator } from "@/lib/indicators";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const VERDICT_ICONS = {
  better: ArrowDown,
  worse: ArrowUp,
  not_significant: Equal,
  neutral: Minus,
};

/**
 * The scenario against its control (same base, same duration). A relative difference
 * under the threshold reads "écart non significatif"; the published version is a separate
 * column, for information, never compared. A verdict is an icon and a word.
 */
export function ComparisonTable({ comparison }: { comparison: ScenarioComparison }) {
  const t = useTranslations("scenarios.comparison");
  const indicators = useTranslations("dashboard.indicators");
  const format = useFormatter();
  const value = (d: IndicatorDelta, v: number | null) =>
    v === null
      ? "—"
      : format.number(v, {
          style: d.indicator === "room_occupancy" ? "percent" : "decimal",
          maximumFractionDigits: d.indicator === "score" ? 0 : 1,
        });
  const relative = (r: number) =>
    format.number(r, { style: "percent", maximumFractionDigits: 1, signDisplay: "exceptZero" });

  return (
    <div className="flex flex-col gap-2">
      <Table aria-label={t("title")}>
        <TableHeader>
          <TableRow>
            <TableHead>{t("indicator")}</TableHead>
            <TableHead className="text-end">{t("control")}</TableHead>
            <TableHead className="text-end">{t("scenario")}</TableHead>
            <TableHead className="text-end">{t("difference")}</TableHead>
            <TableHead>{t("verdict")}</TableHead>
            <TableHead className="border-s border-border text-end text-muted-foreground">
              {t("published", { n: comparison.published_version_number ?? "—" })}
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {comparison.deltas.map((d) => {
            const Icon = VERDICT_ICONS[d.verdict];
            return (
              <TableRow key={d.indicator} data-indicator={d.indicator} data-verdict={d.verdict}>
                <TableCell>
                  {isIndicator(d.indicator) ? indicators(d.indicator) : d.indicator}
                </TableCell>
                <TableCell className="text-end tabular-nums">{value(d, d.control)}</TableCell>
                <TableCell className="text-end tabular-nums">{value(d, d.scenario)}</TableCell>
                <TableCell className="text-end tabular-nums">{relative(d.relative)}</TableCell>
                <TableCell>
                  <span className="flex items-center gap-1.5">
                    <Icon className="size-4" aria-hidden="true" />
                    {t(`verdicts.${d.verdict}`)}
                  </span>
                </TableCell>
                <TableCell className="border-s border-border text-end text-muted-foreground tabular-nums">
                  {value(d, d.published)}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <p className="text-[12px] text-muted-foreground">
        {t("noise", {
          threshold: format.number(comparison.threshold, {
            style: "percent",
            maximumFractionDigits: 1,
          }),
        })}
      </p>
    </div>
  );
}
