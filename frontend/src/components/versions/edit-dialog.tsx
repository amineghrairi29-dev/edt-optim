"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import {
  ApiProblem,
  type Assignment,
  type Day,
  type Edit,
  type EditKind,
  type Effect,
  type Instance,
  type VersionDetail,
  type Week,
} from "@/api/client";
import { versions } from "@/api/endpoints";
import { keys, useEditVersion } from "@/api/queries";
import { Segmented } from "@/components/timetable/segmented";
import type { GridTile } from "@/components/timetable/timetable-grid";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { perWeek } from "@/lib/rhythm";
import { hhmm, namesOf } from "@/lib/timetable";
import { useErrorText } from "@/lib/use-error-text";
import { cn } from "@/lib/utils";

const KEEP = "__keep__";

/**
 * Edit one session of a draft: move it, change its room, or change its lesson's teacher.
 * Before validating, the effect computed by the API (verifier, then independent scorer):
 * refused with the reasons, or the score change per criterion and per audience.
 */
export function EditDialog({
  establishmentId: e,
  version,
  instance,
  assignments,
  tile,
  onClose,
}: {
  establishmentId: string;
  version: VersionDetail;
  instance: Instance;
  assignments: readonly Assignment[];
  tile: GridTile;
  onClose: () => void;
}) {
  const t = useTranslations("versions.edit");
  const days = useTranslations("days");
  const tc = useTranslations("common");
  const { message } = useErrorText();
  const names = namesOf(instance);
  const lesson = instance.lessons.find((l) => l.id === tile.lessonId);
  const current = assignments.find(
    (a) => a.lesson_id === tile.lessonId && a.session_index === tile.sessionIndex,
  );
  const [kind, setKind] = useState<EditKind>("move");
  const [day, setDay] = useState<Day>(tile.day);
  const [start, setStart] = useState(tile.start);
  const [week, setWeek] = useState<Week | null>(tile.week);
  const [room, setRoom] = useState<string>(KEEP);
  const [teacher, setTeacher] = useState<string>("");
  const [reason, setReason] = useState("");
  const ids = {
    day: useId(),
    start: useId(),
    week: useId(),
    room: useId(),
    teacher: useId(),
    reason: useId(),
  };
  const save = useEditVersion(e, version.id);

  const base = { lesson_id: tile.lessonId, session_index: tile.sessionIndex };
  let edit: Edit | null = null;
  if (kind === "move") {
    const moved = day !== tile.day || start !== tile.start || week !== tile.week || room !== KEEP;
    if (moved)
      edit = {
        kind,
        ...base,
        day,
        start_period: start,
        week: week !== tile.week ? week : null,
        room_id: room !== KEEP ? room : null,
      };
  } else if (kind === "room") {
    if (room !== KEEP) edit = { kind, ...base, room_id: room };
  } else if (teacher) {
    edit = { kind, ...base, teacher_id: teacher };
  }

  const preview = useQuery({
    queryKey: [...keys.version(e, version.id), "preview", version.revision, edit],
    queryFn: () => versions.preview(e, version.id, edit as Edit),
    enabled: edit !== null,
    retry: false,
  });
  const staleError =
    save.error instanceof ApiProblem && save.error.problem.errors[0]?.code === "stale_revision";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!edit) return;
    save.mutate(
      { ...edit, revision: version.revision, reason: reason.trim() || null },
      {
        onSuccess: () => {
          toast.success(t("done"));
          onClose();
        },
      },
    );
  };

  const changeKind = (next: EditKind) => {
    setKind(next);
    setRoom(KEEP);
    save.reset();
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <form onSubmit={submit} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>{t("title")}</DialogTitle>
            <DialogDescription>
              {lesson
                ? t("session", {
                    subject: names.subject(lesson.subject_id),
                    audience: names.audience(lesson),
                  })
                : tile.lessonId}
              {current &&
                ` · ${days(current.day)} ${hhmm(instance.grid.periods[current.start_period]?.start ?? "")} · ${names.room(current.room_id)} · ${lesson ? names.teacher(lesson.teacher_id) : ""}`}
            </DialogDescription>
          </DialogHeader>

          <Segmented
            legend={t("title")}
            value={kind}
            onChange={changeKind}
            options={[
              { value: "move", label: t("move") },
              { value: "room", label: t("room") },
              { value: "teacher", label: t("teacher") },
            ]}
          />

          <div className="grid gap-4 sm:grid-cols-2">
            {kind === "move" && (
              <>
                <Field id={ids.day} label={t("day")}>
                  <Select value={day} onValueChange={(v) => setDay(v as Day)}>
                    <SelectTrigger id={ids.day}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {instance.grid.days.map((d) => (
                        <SelectItem key={d} value={d}>
                          {days(d)}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                <Field id={ids.start} label={t("period")}>
                  <Select value={String(start)} onValueChange={(v) => setStart(Number(v))}>
                    <SelectTrigger id={ids.start}>
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {instance.grid.periods.map((p, i) => (
                        <SelectItem key={i} value={String(i)}>
                          {`${hhmm(p.start)} – ${hhmm(p.end)}`}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </Field>
                {tile.week && (
                  <Field id={ids.week} label={t("week")}>
                    <Select value={week ?? "A"} onValueChange={(v) => setWeek(v as Week)}>
                      <SelectTrigger id={ids.week}>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="A">{"A"}</SelectItem>
                        <SelectItem value="B">{"B"}</SelectItem>
                      </SelectContent>
                    </Select>
                  </Field>
                )}
              </>
            )}
            {(kind === "move" || kind === "room") && (
              <Field id={ids.room} label={t("roomField")}>
                <Select value={room} onValueChange={setRoom}>
                  <SelectTrigger id={ids.room}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={KEEP}>
                      {t("keepRoom")}
                      {current ? ` (${names.room(current.room_id)})` : ""}
                    </SelectItem>
                    {instance.rooms
                      .filter((r) => r.id !== current?.room_id)
                      .map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {names.room(r.id)}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </Field>
            )}
            {kind === "teacher" && (
              <div className="flex flex-col gap-2 sm:col-span-2">
                <Field id={ids.teacher} label={t("teacherField")}>
                  <Select value={teacher || undefined} onValueChange={setTeacher}>
                    <SelectTrigger id={ids.teacher}>
                      <SelectValue placeholder="—" />
                    </SelectTrigger>
                    <SelectContent>
                      {instance.teachers
                        .filter((x) => x.id !== lesson?.teacher_id)
                        .map((x) => (
                          <SelectItem key={x.id} value={x.id}>
                            {names.teacher(x.id)}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                </Field>
                <p className="text-[13px] text-muted-foreground">{t("teacherHint")}</p>
              </div>
            )}
          </div>

          <section aria-labelledby="edit-effect" aria-live="polite" className="flex flex-col gap-3">
            <h3 id="edit-effect" className="label-caps">
              {t("effect")}
            </h3>
            {edit === null ? (
              <p className="text-[13px] text-muted-foreground">{t("choose")}</p>
            ) : preview.isPending ? (
              <p className="text-[13px] text-muted-foreground">{t("checking")}</p>
            ) : preview.error ? (
              <p role="alert" className="text-[13px] text-danger">
                {preview.error instanceof ApiProblem && preview.error.problem.errors[0]
                  ? message(preview.error.problem.errors[0])
                  : preview.error.message}
              </p>
            ) : preview.data && !preview.data.allowed ? (
              <div role="alert" className="rounded-md border border-danger/60 bg-danger/15 p-3">
                <p className="font-semibold">{t("refused")}</p>
                <ul className="list-disc ps-5 text-[13px]">
                  {[...new Set(preview.data.violations.map((v) => message(v)))].map((text) => (
                    <li key={text}>{text}</li>
                  ))}
                </ul>
              </div>
            ) : preview.data?.effect ? (
              <EffectView effect={preview.data.effect} />
            ) : null}
          </section>

          <Field id={ids.reason} label={t("reason")}>
            <Input
              id={ids.reason}
              value={reason}
              maxLength={2000}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>

          {save.error && (
            <p role="alert" className="text-[13px] text-danger">
              {staleError
                ? t("stale")
                : save.error.problem.errors[0]
                  ? message(save.error.problem.errors[0])
                  : save.error.message}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              {tc("cancel")}
            </Button>
            <Button type="submit" disabled={!edit || !preview.data?.allowed || save.isPending}>
              {t("submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      {children}
    </div>
  );
}

/** The score before and after, per criterion and per audience (lower is better). */
function EffectView({ effect }: { effect: Effect }) {
  const t = useTranslations("versions.edit");
  const tr = useTranslations("timetable.report");
  const changed = effect.criteria.filter((c) => c.penalty_before !== c.penalty_after);
  return (
    <div className="flex flex-col gap-4" data-effect>
      <p className="flex items-baseline gap-3">
        <span className="text-[13px] text-muted-foreground">{t("total")}</span>
        <Delta before={effect.total_before} after={effect.total_after} weeks={effect.weeks} large />
      </p>
      {changed.length > 0 && (
        <table className="w-full text-[13px]">
          <caption className="sr-only">{t("criterion")}</caption>
          <tbody>
            {changed.map((c) => (
              <tr key={c.criterion} data-criterion={c.criterion} className="border-t border-border">
                <th scope="row" className="py-1.5 text-start font-normal">
                  {tr(`criteria.${c.criterion}`)}
                </th>
                <td className="py-1.5 text-end">
                  <Delta before={c.penalty_before} after={c.penalty_after} weeks={effect.weeks} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="flex flex-col gap-2">
        <h4 className="label-caps">{t("audiences")}</h4>
        <ul className="flex flex-col gap-1 text-[13px]">
          {effect.audiences.map((a) => (
            <li
              key={`${a.kind}:${a.id}`}
              data-audience={`${a.kind}:${a.id}`}
              className="flex flex-wrap items-center justify-between gap-2"
            >
              <span>
                <span className="text-muted-foreground">{`${t(`audience.${a.kind}`)} · `}</span>
                {a.name}
                {a.edited && (
                  <span className="ms-2 rounded-full bg-surface-2 px-2 text-[11.5px]">
                    {t("edited")}
                  </span>
                )}
              </span>
              <Delta before={a.penalty_before} after={a.penalty_after} weeks={effect.weeks} />
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function Delta({
  before,
  after,
  weeks,
  large = false,
}: {
  before: number;
  after: number;
  weeks: number;
  large?: boolean;
}) {
  const diff = after - before;
  return (
    <span className={cn("tabular-nums", large && "font-heading text-[22px] font-bold")}>
      <bdi>{`${perWeek(before, weeks)} → ${perWeek(after, weeks)}`}</bdi>{" "}
      <span
        className={cn(
          "text-[13px] font-semibold",
          diff > 0 && "text-danger",
          diff < 0 && "text-highlight",
          diff === 0 && "text-muted-foreground",
        )}
      >
        <bdi>{`(${diff > 0 ? "+" : ""}${perWeek(diff, weeks)})`}</bdi>
      </span>
    </span>
  );
}
