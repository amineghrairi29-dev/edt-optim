"use client";

import { useFormatter, useTranslations } from "next-intl";

import type { SolveRun } from "@/api/client";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { perWeek } from "@/lib/rhythm";
import { displayStatus, durationS } from "@/lib/runs";
import { cn } from "@/lib/utils";

import { StatusPill } from "./run-badges";

/** Every generation, newest first; "Afficher" puts a run on screen. */
export function RunHistory({
  runs,
  shownId,
  onShow,
}: {
  runs: readonly SolveRun[];
  shownId: string | null;
  onShow: (id: string) => void;
}) {
  const t = useTranslations("timetable.history");
  const format = useFormatter();

  return (
    <section aria-labelledby="history-title" className="flex flex-col gap-3">
      <h2 id="history-title" className="text-[20px] font-bold">
        {t("title")}
      </h2>
      {runs.length === 0 ? (
        <p className="text-muted-foreground">{t("empty")}</p>
      ) : (
        <Table aria-labelledby="history-title">
          <TableHeader>
            <TableRow>
              <TableHead>{t("date")}</TableHead>
              <TableHead>{t("status")}</TableHead>
              <TableHead>{t("startedBy")}</TableHead>
              <TableHead className="text-end">{t("score")}</TableHead>
              <TableHead className="text-end">{t("duration")}</TableHead>
              <TableHead>
                <span className="sr-only">{t("show")}</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {runs.map((run) => {
              const shown = run.id === shownId;
              const seconds = durationS(run);
              return (
                <TableRow
                  key={run.id}
                  aria-current={shown || undefined}
                  className={cn(shown && "bg-surface-2")}
                >
                  <TableCell className="tabular-nums">
                    {format.dateTime(new Date(run.created_at), {
                      dateStyle: "short",
                      timeStyle: "short",
                    })}
                  </TableCell>
                  <TableCell>
                    <StatusPill status={displayStatus(run)} />
                  </TableCell>
                  <TableCell>{run.started_by ?? t("none")}</TableCell>
                  <TableCell className="text-end tabular-nums">
                    {run.objective_value === null || run.objective_value === undefined
                      ? t("none")
                      : perWeek(run.objective_value, run.weeks)}
                  </TableCell>
                  <TableCell className="text-end tabular-nums">
                    {seconds === null
                      ? t("none")
                      : t("seconds", { seconds: format.number(seconds) })}
                  </TableCell>
                  <TableCell className="text-end">
                    <Button
                      variant="outline"
                      size="xs"
                      disabled={shown}
                      onClick={() => onShow(run.id)}
                    >
                      {shown ? t("shown") : t("show")}
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </section>
  );
}
