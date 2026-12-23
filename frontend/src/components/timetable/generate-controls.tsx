"use client";

import { Play, Square, StopCircle } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import type { ApiProblem } from "@/api/client";
import { useCancelSolve, useSolveDurations, useStartSolve } from "@/api/queries";
import { Button } from "@/components/ui/button";

import { Segmented } from "./segmented";

/** Offered until the server says otherwise (small instances); the mode stays "auto". */
const FALLBACK = { durations: [30, 60, 120], default: 60, large: false };
const LABELS = ["fast", "standard", "deep"] as const;
const LARGE_LABELS = ["fast", "standard", "max"] as const;

/**
 * "Générer" with its duration (three, chosen by the server from the size of the data), or,
 * while a generation is queued or running, "Annuler" — "Arrêter et garder la meilleure
 * solution" once a solution exists (the worker keeps it). The API refuses a second
 * generation (409): the screen then follows the one in progress.
 */
export function GenerateControls({
  establishmentId: e,
  activeRunId,
  hasSolution = false,
  onStarted,
}: {
  establishmentId: string;
  activeRunId: string | null;
  /** The active run already found a solution. */
  hasSolution?: boolean;
  onStarted: (runId: string) => void;
}) {
  const t = useTranslations("timetable");
  const offered = useSolveDurations(e).data ?? FALLBACK;
  const [chosen, setChosen] = useState<number | null>(null);
  const duration = chosen !== null && offered.durations.includes(chosen) ? chosen : offered.default;
  const labels = offered.large ? LARGE_LABELS : LABELS;
  const start = useStartSolve(e);
  const cancel = useCancelSolve(e);
  const [cancelled, setCancelled] = useState<string | null>(null);

  if (activeRunId !== null) {
    const stopping = cancel.isPending || cancelled === activeRunId;
    return (
      <Button
        variant={hasSolution ? "default" : "destructive"}
        disabled={stopping}
        onClick={() => cancel.mutate(activeRunId, { onSuccess: () => setCancelled(activeRunId) })}
      >
        {hasSolution ? <StopCircle aria-hidden="true" /> : <Square aria-hidden="true" />}
        {hasSolution
          ? t(stopping ? "generate.stopping" : "generate.stop")
          : t(stopping ? "generate.cancelling" : "generate.cancel")}
      </Button>
    );
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap items-end gap-3">
        <Segmented
          legend={t("generate.duration")}
          value={String(duration)}
          disabled={start.isPending}
          options={offered.durations.map((seconds, i) => ({
            value: String(seconds),
            label: t(`generate.${labels[i] ?? "standard"}`),
            hint: t("generate.seconds", { seconds }),
          }))}
          onChange={(value) => setChosen(Number(value))}
        />
        <Button
          disabled={start.isPending}
          onClick={() => start.mutate(duration, { onSuccess: (run) => onStarted(run.id) })}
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
