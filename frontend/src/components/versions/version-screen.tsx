"use client";

import { ArrowLeft, GitCompareArrows, PencilLine, Send, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import type { EditRead, Instance, VersionDetail } from "@/api/client";
import {
  useCanEdit,
  useCreateVersion,
  useDeleteVersion,
  useSubjectColours,
  useTerms,
  useVersion,
  useVersionAssignments,
  useVersionEdits,
  useVersionInstance,
  useVersions,
} from "@/api/queries";
import { ErrorState, LoadingState } from "@/components/states";
import { ExportControls } from "@/components/timetable/export-controls";
import { ScoreValue } from "@/components/timetable/run-badges";
import { ScoreReport } from "@/components/timetable/score-report";
import { TimetableGrid, type GridTile } from "@/components/timetable/timetable-grid";
import { ViewPicker } from "@/components/timetable/view-picker";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { routes } from "@/lib/routes";
import {
  fromAssignments,
  inView,
  namesOf,
  resolveView,
  sessionKey,
  timetableIndex,
  viewOptions,
  type View,
} from "@/lib/timetable";
import { publishedOf } from "@/lib/versions";

import { EditDialog } from "./edit-dialog";
import { PublishDialog } from "./publish-dialog";
import { VersionStatusPill } from "./version-status";

/**
 * One version: status, score, actions (publish, revise, delete), the grid and the score
 * report. In a draft, an admin clicks a session to edit it; every edit is in the log.
 */
export function VersionScreen({
  establishmentId: e,
  versionId,
}: {
  establishmentId: string;
  versionId: string;
}) {
  const t = useTranslations("versions");
  const version = useVersion(e, versionId);
  const instance = useVersionInstance(e, versionId);
  const assignments = useVersionAssignments(e, versionId);
  const failed = version.error ?? instance.error ?? assignments.error;

  return (
    <section aria-labelledby="page-title" className="flex flex-col gap-6">
      <Link
        href={routes.versions(e)}
        className="flex w-fit items-center gap-2 text-[13px] text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4 rtl:rotate-180" aria-hidden="true" />
        {t("detail.back")}
      </Link>
      {failed ? (
        <ErrorState
          error={failed}
          onRetry={() =>
            void Promise.all([version.refetch(), instance.refetch(), assignments.refetch()])
          }
        />
      ) : !version.data || !instance.data || !assignments.data ? (
        <LoadingState label={t("loading")} />
      ) : (
        <VersionView
          establishmentId={e}
          version={version.data}
          instance={instance.data}
          assignments={assignments.data}
        />
      )}
    </section>
  );
}

function VersionView({
  establishmentId: e,
  version,
  instance,
  assignments,
}: {
  establishmentId: string;
  version: VersionDetail;
  instance: Instance;
  assignments: Parameters<typeof fromAssignments>[0];
}) {
  const t = useTranslations("versions");
  const tc = useTranslations("common");
  const tt = useTranslations("timetable");
  const format = useFormatter();
  const router = useRouter();
  const canEdit = useCanEdit(e);
  const terms = useTerms(e);
  const list = useVersions(e);
  const revise = useCreateVersion(e);
  const remove = useDeleteVersion(e);
  const colours = useSubjectColours(e).data;
  const [chosen, setChosen] = useState<View | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [editing, setEditing] = useState<GridTile | null>(null);

  const draft = version.status === "draft";
  const editable = draft && canEdit;
  const view = resolveView(instance, chosen);
  const index = useMemo(() => timetableIndex(instance), [instance]);
  const tiles = useMemo<GridTile[]>(
    () =>
      fromAssignments(assignments).map((p) => ({
        ...p,
        key: sessionKey(p.lessonId, p.sessionIndex),
      })),
    [assignments],
  );
  const shown = view === null ? [] : tiles.filter((tile) => inView(index, tile, view));
  const term = terms.data?.find((x) => x.id === version.term_id);
  const published = list.data ? publishedOf(list.data, version.term_id) : null;
  const date = (value: string) =>
    format.dateTime(new Date(value), { dateStyle: "medium", timeStyle: "short" });
  const viewName = view
    ? (viewOptions(instance, view.kind).find((o) => o.id === view.id)?.label ?? view.id)
    : "";

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 rounded-xl bg-surface p-5">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <h1 id="page-title" className="font-heading text-[32px] leading-none font-bold">
                {t("number", { n: version.number })}
              </h1>
              <VersionStatusPill status={version.status} />
              {term && <span className="text-muted-foreground">{term.label}</span>}
            </div>
            <p className="text-[13px] text-muted-foreground">
              {t("list.created", {
                name: version.created_by ?? "—",
                date: date(version.created_at),
              })}
              {version.published_at &&
                ` · ${t("list.published", { name: version.published_by ?? "—", date: date(version.published_at) })}`}
              {draft && ` · ${t("detail.revision", { n: version.revision })}`}
            </p>
            {version.note && <p>{version.note}</p>}
          </div>
          <ScoreValue value={version.score_total} weeks={version.weeks} />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          {editable && (
            <Button onClick={() => setPublishing(true)}>
              <Send aria-hidden="true" className="rtl:-scale-x-100" />
              {t("detail.publish")}
            </Button>
          )}
          {canEdit && !draft && (
            <Button
              variant="outline"
              disabled={revise.isPending}
              onClick={() =>
                revise.mutate(
                  { from_version_id: version.id },
                  { onSuccess: (copy) => router.push(routes.version(e, copy.id)) },
                )
              }
            >
              <PencilLine aria-hidden="true" />
              {t("detail.revise")}
            </Button>
          )}
          <Button asChild variant="outline">
            <Link href={routes.versionChanges(e, version.id)}>
              <GitCompareArrows aria-hidden="true" />
              {t("detail.changes")}
            </Link>
          </Button>
          {editable && (
            <Button variant="destructive" onClick={() => setDeleting(true)}>
              <Trash2 aria-hidden="true" />
              {t("detail.delete")}
            </Button>
          )}
        </div>
        <p role="note" className="text-[13px] text-muted-foreground">
          {editable
            ? t("detail.editHint")
            : !draft
              ? t("detail.readOnly", { status: t(`status.${version.status}`).toLowerCase() })
              : null}
        </p>
      </div>

      {view && (
        <>
          <ViewPicker instance={instance} view={view} onChange={setChosen} />
          <ExportControls establishmentId={e} versionId={version.id} view={view} />
          <div className="grid items-start gap-6 2xl:grid-cols-[minmax(0,1fr)_22rem]">
            <TimetableGrid
              instance={instance}
              view={view}
              label={tt("grid.label", { name: viewName })}
              tiles={shown}
              colours={colours}
              overlay={shown.length === 0 ? tt("grid.noSession") : undefined}
              renderTile={
                editable
                  ? (tile, content, style) => (
                      <li key={tile.key} style={style} className="list-none">
                        <button
                          type="button"
                          data-edit-tile={tile.key}
                          onClick={() => setEditing(tile)}
                          className="block size-full cursor-pointer rounded-md text-start focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
                        >
                          {content}
                        </button>
                      </li>
                    )
                  : undefined
              }
            />
            <div className="flex flex-col gap-6">
              <ScoreReport
                report={version.score}
                instance={instance}
                selected={null}
                onSelect={() => {}}
              />
              <EditLog establishmentId={e} versionId={version.id} instance={instance} />
            </div>
          </div>
        </>
      )}

      {editable && (
        <>
          <PublishDialog
            establishmentId={e}
            version={version}
            instance={instance}
            published={published}
            open={publishing}
            onOpenChange={setPublishing}
          />
          {editing && (
            <EditDialog
              establishmentId={e}
              version={version}
              instance={instance}
              assignments={assignments}
              tile={editing}
              onClose={() => setEditing(null)}
            />
          )}
          <AlertDialog open={deleting} onOpenChange={setDeleting}>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>{t("detail.deleteConfirm")}</AlertDialogTitle>
                <AlertDialogDescription>{t("detail.deleteHint")}</AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>{tc("cancel")}</AlertDialogCancel>
                <AlertDialogAction
                  onClick={() =>
                    remove.mutate(version.id, {
                      onSuccess: () => router.push(routes.versions(e)),
                    })
                  }
                >
                  {tc("delete")}
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </>
      )}
    </div>
  );
}

/** The manual edits of the version, newest first. */
function EditLog({
  establishmentId,
  versionId,
  instance,
}: {
  establishmentId: string;
  versionId: string;
  instance: Instance;
}) {
  const t = useTranslations("versions");
  const days = useTranslations("days");
  const format = useFormatter();
  const edits = useVersionEdits(establishmentId, versionId);
  const names = namesOf(instance);
  const slot = (side: EditRead["before"]) => {
    const period = instance.grid.periods[Number(side.start_period)];
    const time = period ? period.start.slice(0, 5) : String(side.start_period);
    const week = side.week ? ` · ${t("diff.week", { week: String(side.week) })}` : "";
    return `${t("diff.slot", { day: days(String(side.day) as "MON"), time })}${week}`;
  };
  const describe = (edit: EditRead) => {
    const lesson = instance.lessons.find((l) => l.id === edit.lesson_id);
    const session = lesson
      ? t("edit.session", {
          subject: names.subject(lesson.subject_id),
          audience: names.audience(lesson),
        })
      : edit.lesson_id;
    if (edit.kind === "teacher")
      return t("log.teacher", {
        session,
        before: names.teacher(String(edit.before.teacher_id)),
        after: names.teacher(String(edit.after.teacher_id)),
      });
    if (edit.kind === "room")
      return t("log.room", {
        session,
        before: names.room(String(edit.before.room_id)),
        after: names.room(String(edit.after.room_id)),
      });
    return t("log.move", { session, before: slot(edit.before), after: slot(edit.after) });
  };
  return (
    <section aria-labelledby="edit-log" className="flex flex-col gap-3 rounded-xl bg-surface p-5">
      <h2 id="edit-log" className="text-[17px] font-semibold">
        {t("detail.edits")}
      </h2>
      {!edits.data || edits.data.length === 0 ? (
        <p className="text-[13px] text-muted-foreground">{t("detail.noEdits")}</p>
      ) : (
        <ol className="flex flex-col gap-3">
          {[...edits.data].reverse().map((edit) => (
            <li
              key={edit.id}
              data-edit-kind={edit.kind}
              className="flex flex-col gap-1 text-[13px]"
            >
              <span>{describe(edit)}</span>
              <span className="text-muted-foreground">
                {t("log.by", {
                  name: edit.user ?? "—",
                  date: format.dateTime(new Date(edit.created_at), {
                    dateStyle: "short",
                    timeStyle: "short",
                  }),
                })}
                {edit.after_publication && ` · ${t("log.afterPublication")}`}
              </span>
              {edit.reason && <span className="italic">{edit.reason}</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
