"use client";

import { Play, Square } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import type { ApiProblem } from "@/api/client";
import { useCancelSolve, useStartSolve } from "@/api/queries";
import { Button } from "@/components/ui/button";

import { Segmented } from "./segmented";

/** The three durations offered; the mode stays "auto" (never shown). */
export const DURATIONS = { fast: 30, standard: 60, deep: 120 } as const;
type Duration = keyof typeof DURATIONS;

/**
 * "Générer" with its duration, or "Annuler" while a generation is queued or running. The API
 * refuses a second generation (409): the screen then follows the one in progress.
 */
export function GenerateControls({
  establishmentId: e,
  activeRunId,
  onStarted,
}: {
  establishmentId: string;
  activeRunId: string | null;
  onStarted: (runId: string) => void;
}) {
  const t = useTranslations("timetable");
  const [duration, setDuration] = useState<Duration>("standard");
  const start = useStartSolve(e);
  const cancel = useCancelSolve(e);
  const [cancelled, setCancelled] = useState<string | null>(null);

  if (activeRunId !== null) {
    const cancelling = cancel.isPending || cancelled === activeRunId;
    return (
      <Button
        variant="destructive"
        disabled={cancelling}
        onClick={() => cancel.mutate(activeRunId, { onSuccess: () => setCancelled(activeRunId) })}
      >
        <Square aria-hidden="true" />
        {cancelling ? t("generate.cancelling") : t("generate.cancel")}
      </Button>
    );
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap items-end gap-3">
        <Segmented
          legend={t("generate.duration")}
          value={duration}
          disabled={start.isPending}
          options={(Object.keys(DURATIONS) as Duration[]).map((key) => ({
            value: key,
            label: t(`generate.${key}`),
            hint: t("generate.seconds", { seconds: DURATIONS[key] }),
          }))}
          onChange={setDuration}
        />
        <Button
          disabled={start.isPending}
          onClick={() =>
            start.mutate(DURATIONS[duration], { onSuccess: (run) => onStarted(run.id) })
          }
        >
          <Play aria-hidden="true" />
          {start.isPending ? t("generate.running") : t("generate.button")}
        </Button>
      </div>
      {start.isError && (
        <p role="alert" className="max-w-md text-end text-[13px] text-danger">
          {t(startError(start.error))}
        </p>
      )}
    </div>
  );
}

function startError(error: ApiProblem) {
  if (error.status === 422) return "messages.invalidData" as const;
  if (error.status === 409) return "messages.inProgress" as const;
  return "messages.queueDown" as const;
}
