"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { useCanEdit, useSolves } from "@/api/queries";
import { EmptyState, ErrorState, LoadingState } from "@/components/states";
import { isActive, pickRun } from "@/lib/runs";

import { GenerateControls } from "./generate-controls";
import { RunHistory } from "./run-history";
import { RunPanel } from "./run-panel";

/**
 * The timetable screen: the run chosen in the URL (`?run=`), else the one in progress, else
 * the latest succeeded one; a Zellige empty state when there is none.
 */
export function TimetableScreen({ establishmentId: e }: { establishmentId: string }) {
  const t = useTranslations("timetable");
  const runs = useSolves(e);
  // Readers follow and export the runs; only admins start or cancel one.
  const canEdit = useCanEdit(e);
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const chosen = search.get("run");
  const activeRunId = runs.data?.find(isActive)?.id ?? null;
  // The run followed live stays shown once it ends, even if cancelled or without a solution.
  const [followed, setFollowed] = useState<string | null>(null);
  if (activeRunId !== null && activeRunId !== followed) setFollowed(activeRunId);
  // The run that already has a solution: "Annuler" becomes "Arrêter et garder…".
  const [solved, setSolved] = useState<string | null>(null);

  const show = (id: string) => {
    const params = new URLSearchParams(search);
    params.set("run", id);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const shownId = chosen ?? followed ?? (runs.data ? (pickRun(runs.data)?.id ?? null) : null);

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 id="page-title" className="text-[28px] font-bold">
          {t("title")}
        </h1>
        {runs.data && canEdit && (
          <GenerateControls
            establishmentId={e}
            activeRunId={activeRunId}
            hasSolution={activeRunId !== null && solved === activeRunId}
            onStarted={show}
          />
        )}
      </div>
      {runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : !runs.data && !chosen ? (
        <LoadingState label={t("loading")} />
      ) : shownId === null ? (
        <EmptyState message={t("empty")} />
      ) : (
        <RunPanel key={shownId} establishmentId={e} runId={shownId} onSolution={setSolved} />
      )}
      {runs.data && runs.data.length > 0 && (
        <RunHistory runs={runs.data} shownId={shownId} onShow={show} />
      )}
    </section>
  );
}
