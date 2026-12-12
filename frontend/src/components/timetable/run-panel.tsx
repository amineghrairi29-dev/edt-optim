"use client";

import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";

import type { Instance, SolveRunDetail } from "@/api/client";
import { useSolve, useSolveAssignments, useSolveInstance } from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { displayStatus, hasTimetable } from "@/lib/runs";
import {
  fromAssignments,
  inView,
  lessonsById,
  resolveView,
  sessionKey,
  viewOptions,
  type Placement,
  type View,
} from "@/lib/timetable";

import { ScoreValue, StatusPill, VerifiedBadge } from "./run-badges";
import { TimetableGrid, type GridTile } from "./timetable-grid";
import { ViewPicker } from "./view-picker";

/** One run: its own data (snapshot), badges, the view picker and the grid. */
export function RunPanel({
  establishmentId: e,
  runId,
}: {
  establishmentId: string;
  runId: string;
}) {
  const t = useTranslations("timetable");
  const instance = useSolveInstance(e, runId);
  const run = useSolve(e, runId);
  const stored = run.data !== undefined && hasTimetable(run.data);
  const assignments = useSolveAssignments(e, runId, stored);

  const failed = instance.error ?? run.error ?? assignments.error;
  if (failed) {
    return (
      <ErrorState
        error={failed}
        onRetry={() => void Promise.all([instance.refetch(), run.refetch()])}
      />
    );
  }
  if (!instance.data || !run.data || (stored && !assignments.data)) {
    return <LoadingState label={t("loading")} />;
  }
  return (
    <RunView
      instance={instance.data}
      run={run.data}
      placements={assignments.data ? fromAssignments(assignments.data) : []}
    />
  );
}

function RunView({
  instance,
  run,
  placements,
}: {
  instance: Instance;
  run: SolveRunDetail;
  placements: readonly Placement[];
}) {
  const t = useTranslations("timetable");
  const [chosen, setChosen] = useState<View | null>(null);
  const view = resolveView(instance, chosen);
  const lessons = useMemo(() => lessonsById(instance), [instance]);
  const status = displayStatus(run);
  const stored = hasTimetable(run);

  const tiles: GridTile[] = useMemo(
    () =>
      view === null
        ? []
        : placements
            .filter((p) => inView(lessons, p, view))
            .map((p) => ({ ...p, key: sessionKey(p.lessonId, p.sessionIndex) })),
    [placements, lessons, view],
  );

  const viewName = view
    ? (viewOptions(instance, view.kind).find((o) => o.id === view.id)?.label ?? view.id)
    : "";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-6 rounded-xl bg-surface p-5">
        <div className="flex flex-wrap items-center gap-3">
          <StatusPill status={status} />
          {stored && <VerifiedBadge />}
        </div>
        <ScoreValue value={run.score?.total ?? run.objective_value} />
      </div>

      {!stored ? (
        <p role="status" className="text-muted-foreground">
          {t(statusMessage(status))}
        </p>
      ) : view === null ? null : (
        <>
          <ViewPicker instance={instance} view={view} onChange={setChosen} />
          <TimetableGrid
            instance={instance}
            view={view}
            label={t("grid.label", { name: viewName })}
            tiles={tiles}
            overlay={tiles.length === 0 ? t("grid.noSession") : undefined}
          />
        </>
      )}
    </div>
  );
}

function statusMessage(status: ReturnType<typeof displayStatus>) {
  switch (status) {
    case "infeasible":
      return "messages.infeasible" as const;
    case "noSolution":
      return "messages.noSolution" as const;
    case "failed":
      return "messages.failed" as const;
    case "cancelled":
      return "messages.cancelledEmpty" as const;
    case "queued":
      return "messages.queued" as const;
    default:
      return "noTimetable" as const;
  }
}
