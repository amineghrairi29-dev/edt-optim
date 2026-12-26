"use client";

import { useQueryClient } from "@tanstack/react-query";
import { History } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { useTranslations } from "next-intl";
import Link from "next/link";
import { memo, useCallback, useEffect, useMemo, useState } from "react";

import type { Instance, SolveRun, SolveRunDetail } from "@/api/client";
import { DiagnosisBox } from "@/components/scenarios/diagnosis-box";
import {
  keys,
  useCanEdit,
  useSolve,
  useSolveAssignments,
  useSolveInstance,
  useSubjectColours,
} from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import { displayStatus, hasTimetable, isActive, type DisplayStatus } from "@/lib/runs";
import { matchSessions, type KeyedPlacement } from "@/lib/match-sessions";
import type { StreamState } from "@/lib/solve-stream";
import {
  fromAssignments,
  inView,
  namesOf,
  timetableIndex,
  resolveView,
  roomsPending,
  viewOptions,
  type Placement,
  type View,
} from "@/lib/timetable";

import { ElapsedBar } from "./elapsed-bar";
import { ExportControls } from "./export-controls";
import { ScoreValue, StatusPill, VerifiedBadge } from "./run-badges";
import { AnimatedGrid } from "./animated-grid";
import { ScoreReport, penaltyTarget } from "./score-report";
import { useSolveStream } from "./use-solve-stream";
import { ViewPicker } from "./view-picker";

/**
 * One run: its own data (snapshot), badges, the view picker and the grid. While the run is
 * queued or running, it follows the SSE stream; once it ends, the stored sessions (verified,
 * with their rooms) replace the last snapshot.
 */
export const RunPanel = memo(function RunPanel({
  establishmentId: e,
  runId,
  onSolution,
}: {
  establishmentId: string;
  runId: string;
  /** Called once the followed run has found a solution (it can then be stopped and kept). */
  onSolution?: (runId: string) => void;
}) {
  const t = useTranslations("timetable");
  const client = useQueryClient();
  const instance = useSolveInstance(e, runId);
  const run = useSolve(e, runId);
  const stored = run.data !== undefined && hasTimetable(run.data);
  const assignments = useSolveAssignments(e, runId, stored);

  const onFinal = useCallback(() => {
    void client.invalidateQueries({ queryKey: keys.solve(e, runId) });
    void client.invalidateQueries({ queryKey: keys.solves(e), exact: true });
  }, [client, e, runId]);
  const stream = useSolveStream(e, runId, {
    enabled: run.data !== undefined && isActive(run.data),
    onFinal,
  });

  // A run can end before its panel opens (a small instance solves in under a second): no
  // stream then reports its end, and a list read at the start would keep it active, with
  // "Annuler" in place of "Générer". Seen ended here: read the list again if it disagrees.
  const ended = run.data !== undefined && !isActive(run.data);
  useEffect(() => {
    if (!ended) return;
    const list = client.getQueryData<SolveRun[]>(keys.solves(e));
    if (list?.some((r) => r.id === runId && isActive(r))) {
      void client.invalidateQueries({ queryKey: keys.solves(e), exact: true });
    }
  }, [ended, client, e, runId]);

  const found = stream.progress !== null;
  useEffect(() => {
    if (found) onSolution?.(runId);
  }, [found, onSolution, runId]);

  const storedPlacements = useMemo(
    () => (assignments.data ? fromAssignments(assignments.data) : null),
    [assignments.data],
  );

  const failed = instance.error ?? run.error ?? assignments.error;
  if (failed) {
    return (
      <ErrorState
        error={failed}
        onRetry={() => void Promise.all([instance.refetch(), run.refetch()])}
      />
    );
  }
  const waitingForSessions = stored && !assignments.data && stream.placements === null;
  if (!instance.data || !run.data || waitingForSessions) {
    return <LoadingState label={t("loading")} />;
  }
  return (
    <RunView
      establishmentId={e}
      instance={instance.data}
      run={run.data}
      stream={stream}
      placements={(stored ? storedPlacements : null) ?? stream.placements ?? NONE}
    />
  );
});

function RunView({
  establishmentId,
  instance,
  run,
  stream,
  placements,
}: {
  establishmentId: string;
  instance: Instance;
  run: SolveRunDetail;
  stream: StreamState;
  placements: readonly Placement[];
}) {
  const t = useTranslations("timetable");
  const tv = useTranslations("versions");
  const canEdit = useCanEdit(establishmentId);
  const reduce = useReducedMotion() ?? false;
  const [chosen, setChosen] = useState<View | null>(null);
  const [penalty, setPenalty] = useState<number | null>(null);
  const view = resolveView(instance, chosen);
  const index = useMemo(() => timetableIndex(instance), [instance]);
  const names = useMemo(() => namesOf(instance), [instance]);
  const colours = useSubjectColours(establishmentId).data;

  // Live until the stored run says it ended (the final event comes slightly before).
  const live = isActive(run);
  const status: DisplayStatus = stream.final
    ? displayStatus(stream.final)
    : live
      ? displayStatus({ job_status: stream.jobStatus ?? run.job_status })
      : displayStatus(run);
  const stored = hasTimetable(run);
  const finished = stream.final !== null || !live;
  const showGrid = stored || (!finished && status === "running") || placements.length > 0;
  const pending = roomsPending(placements);

  const matched = useMatchedTiles(placements);
  const selectedPenalty = penalty !== null && stored ? run.score?.penalties[penalty] : undefined;
  const target = selectedPenalty ? penaltyTarget(selectedPenalty, instance) : null;
  const selectPenalty = (index: number | null) => {
    setPenalty(index);
    const next = index === null ? undefined : run.score?.penalties[index];
    const nextView = next ? penaltyTarget(next, instance).view : null;
    if (nextView) setChosen(nextView); // show the teacher or group concerned
  };
  const tiles = useMemo(
    () => (view === null ? [] : matched.filter((p) => inView(index, p, view))),
    [matched, index, view],
  );

  const viewName = view
    ? (viewOptions(instance, view.kind).find((o) => o.id === view.id)?.label ?? view.id)
    : "";
  const score =
    stored && run.score
      ? run.score.total
      : (stream.progress?.objective_value ?? run.objective_value);
  const overlay =
    view?.kind === "room" && pending
      ? t("grid.roomsAtEnd")
      : tiles.length === 0 && finished
        ? t("grid.noSession")
        : undefined;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 rounded-xl bg-surface p-5">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <StatusPill status={status} celebrate={stream.final?.status === "OPTIMAL"} />
              {stored && <VerifiedBadge />}
              {stream.progress && (
                <span className="text-[13px] text-muted-foreground tabular-nums">
                  {t("badges.solution", { n: stream.progress.solution_count })}
                </span>
              )}
            </div>
            {stream.connection === "reconnecting" && !finished && (
              <p role="status" className="text-[13px] text-muted-foreground">
                {t("messages.reconnecting")}
              </p>
            )}
          </div>
          <ScoreValue value={score} weeks={run.weeks} />
        </div>
        {(live || stream.progress) && (
          <ElapsedBar
            limitS={run.params.time_limit_s}
            elapsedS={stream.progress?.elapsed_s ?? null}
            startedAt={run.started_at}
            running={!finished && status === "running"}
          />
        )}
      </div>

      {status === "queued" && !finished && stream.solveWorker === false ? (
        <div
          role="status"
          className="flex flex-col gap-1 rounded-md border border-danger/60 bg-danger/15 p-4"
        >
          <p className="font-semibold">{t("messages.noWorker")}</p>
          <p className="text-[13px] text-muted-foreground">{t("messages.noWorkerHint")}</p>
        </div>
      ) : status === "queued" && !finished ? (
        <p role="status" className="text-muted-foreground">
          {t("messages.queued")}
        </p>
      ) : !showGrid ? (
        <>
          <p role="status" className="text-muted-foreground">
            {t(statusMessage(status))}
          </p>
          {run.diagnosis && <DiagnosisBox diagnosis={run.diagnosis} names={names} />}
        </>
      ) : view === null ? null : (
        <>
          {status === "cancelled" && stored && (
            <p className="text-muted-foreground">{t("messages.cancelled")}</p>
          )}
          <ViewPicker instance={instance} view={view} onChange={setChosen} />
          {stored && (
            <div className="flex flex-wrap items-end justify-between gap-4">
              <ExportControls establishmentId={establishmentId} runId={run.id} view={view} />
              {canEdit && (
                <Button asChild variant="outline" size="sm">
                  <Link href={`${routes.versions(establishmentId)}?fromRun=${run.id}`}>
                    <History aria-hidden="true" />
                    {tv("create.fromRun")}
                  </Link>
                </Button>
              )}
            </div>
          )}
          <div className="grid items-start gap-6 2xl:grid-cols-[minmax(0,1fr)_22rem]">
            <motion.div
              key={`${view.kind}:${view.id}`}
              initial={reduce ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, ease: "easeOut" }}
            >
              <AnimatedGrid
                instance={instance}
                view={view}
                label={t("grid.label", { name: viewName })}
                tiles={tiles}
                colours={colours}
                highlight={target?.highlight ?? null}
                overlay={overlay}
              />
            </motion.div>
            {stored && run.score && (
              <ScoreReport
                report={run.score}
                instance={instance}
                selected={penalty}
                onSelect={selectPenalty}
              />
            )}
          </div>
        </>
      )}
    </div>
  );
}

const NONE: readonly Placement[] = [];

/**
 * Tiles with keys kept from one solution to the next (see matchSessions), for every session:
 * filtering by view comes after, so a tile keeps its key when it leaves a view and comes back.
 */
function useMatchedTiles(placements: readonly Placement[]): readonly KeyedPlacement[] {
  const [state, setState] = useState(() => ({
    source: placements,
    tiles: matchSessions([], placements),
  }));
  if (state.source === placements) return state.tiles;
  const tiles = matchSessions(state.tiles, placements); // derived state: a new solution
  setState({ source: placements, tiles });
  return tiles;
}

function statusMessage(status: DisplayStatus) {
  switch (status) {
    case "infeasible":
      return "messages.infeasible" as const;
    case "noSolution":
      return "messages.noSolution" as const;
    case "failed":
      return "messages.failed" as const;
    case "cancelled":
      return "messages.cancelledEmpty" as const;
    default:
      return "noTimetable" as const;
  }
}
