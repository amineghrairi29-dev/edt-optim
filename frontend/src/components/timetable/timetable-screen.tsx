"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";

import { useSolves } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { pickRun } from "@/lib/runs";

import { RunPanel } from "./run-panel";

/**
 * The timetable screen: the run chosen in the URL (`?run=`), else the one in progress, else
 * the latest succeeded one; a Zellige empty state when there is none.
 */
export function TimetableScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("timetable");
  const runs = useSolves(e);
  const search = useSearchParams();
  const chosen = search.get("run");

  const shownId = chosen ?? (runs.data ? (pickRun(runs.data)?.id ?? null) : null);

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <h1 id="page-title" className="text-[28px] font-bold">
        {t("title")}
      </h1>
      {runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : !runs.data && !chosen ? (
        <LoadingState label={t("loading")} />
      ) : shownId === null ? (
        <EmptyState message={t("empty")} />
      ) : (
        <RunPanel key={shownId} establishmentId={e} runId={shownId} />
      )}
    </section>
  );
}
