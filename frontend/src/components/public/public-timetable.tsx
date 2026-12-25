"use client";

import { ArrowRight, CalendarPlus, Copy } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import type {
  Day,
  PublicChange,
  PublicPlacement,
  PublicSession,
  PublicTimetable as Page,
} from "@/api/client";
import { publicPages } from "@/api/endpoints";
import { usePublicGroup } from "@/api/queries";
import { LoadingState } from "@/components/states";
import { Segmented } from "@/components/timetable/segmented";
import { Button } from "@/components/ui/button";
import type { Choice } from "@/lib/public-choice";
import { defaultDay, defaultShown, letterOf, sessionsOf, type Shown } from "@/lib/public-week";
import { isTileName, tileStyle } from "@/lib/tiles";
import { cn } from "@/lib/utils";

import { Unavailable } from "./public-screen";

const time = (value: string) => value.slice(0, 5);
const day = (iso: string) => new Date(`${iso}T12:00:00`);

export function PublicTimetable({
  token,
  choice,
  onChangeGroup,
}: {
  token: string;
  choice: Choice;
  onChangeGroup: () => void;
}) {
  const t = useTranslations("public");
  const page = usePublicGroup(token, choice.group, choice.subgroup);
  if (page.error) return <Unavailable error={page.error} />;
  if (!page.data) return <LoadingState label={t("loading")} />;
  return (
    <Timetable
      key={`${choice.group}:${choice.subgroup}`}
      token={token}
      page={page.data}
      onChangeGroup={onChangeGroup}
    />
  );
}

function Timetable({
  token,
  page,
  onChangeGroup,
}: {
  token: string;
  page: Page;
  onChangeGroup: () => void;
}) {
  const t = useTranslations("public");
  const format = useFormatter();
  const [shown, setShown] = useState<Shown>(() => defaultShown(page));
  const [openDay, setOpenDay] = useState<Day>(() => defaultDay(page, defaultShown(page)));
  const letter = letterOf(page, shown);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="font-heading text-[28px] leading-tight font-bold">
            {page.group.name}
            {page.subgroup && (
              <span className="text-muted-foreground">
                {" · "}
                {page.subgroup.name}
              </span>
            )}
          </h1>
          <p className="text-[14px] text-muted-foreground">
            {t("published", {
              date: format.dateTime(new Date(page.published_at), { dateStyle: "long" }),
            })}
          </p>
        </div>
        <Button type="button" variant="outline" onClick={onChangeGroup}>
          {t("changeGroup")}
        </Button>
      </div>

      {page.changes && <Changes page={page} />}

      <WeekBar page={page} shown={shown} onShow={setShown} />

      <Days page={page} letter={letter} openDay={openDay} onOpen={setOpenDay} />

      <Subscribe token={token} page={page} />
    </div>
  );
}

function WeekBar({
  page,
  shown,
  onShow,
}: {
  page: Page;
  shown: Shown;
  onShow: (shown: Shown) => void;
}) {
  const t = useTranslations("public.week");
  const format = useFormatter();
  const week = page.week;
  if (week === null) return null;
  const date = (iso: string) => format.dateTime(day(iso), { day: "numeric", month: "long" });

  if (week.phase === "teaching" && week.current) {
    const options = [
      {
        value: "current" as const,
        label: `${t("current")} · ${t("letter", { week: week.current.week })}`,
      },
      ...(week.next
        ? [
            {
              value: "next" as const,
              label: `${t("next")} · ${t("letter", { week: week.next.week })}`,
            },
          ]
        : []),
    ];
    return (
      <div className="flex flex-col gap-1">
        <Segmented legend={t("label")} value={shown} options={options} onChange={onShow} />
        {shown === "next" && week.next && (
          <p className="text-[14px] text-muted-foreground">
            {t("of", { date: date(week.next.monday) })}
          </p>
        )}
      </div>
    );
  }
  const message =
    week.phase === "holiday"
      ? week.next
        ? `${t("holiday")} · ${t("resume", { date: date(week.next.monday), week: week.next.week })}`
        : t("holiday")
      : week.phase === "before" && week.next
        ? t("before", { date: date(week.next.monday), week: week.next.week })
        : t("after");
  return (
    <p
      role="status"
      data-phase={week.phase}
      className="rounded-lg bg-surface-2 px-4 py-3 text-[16px] font-semibold"
    >
      {message}
    </p>
  );
}

function Days({
  page,
  letter,
  openDay,
  onOpen,
}: {
  page: Page;
  letter: Page["sessions"][number]["week"];
  openDay: Day;
  onOpen: (day: Day) => void;
}) {
  const t = useTranslations("public");
  const days = useTranslations("days");
  const short = useTranslations("daysShort");
  return (
    <section aria-label={t("days")} className="flex flex-col gap-3">
      {/* Phones: one day at a time. */}
      <div role="tablist" aria-label={t("days")} className="flex gap-1 overflow-x-auto md:hidden">
        {page.days.map((d) => (
          <button
            key={d}
            type="button"
            role="tab"
            id={`tab-${d}`}
            aria-selected={d === openDay}
            aria-controls={`day-${d}`}
            onClick={() => onOpen(d)}
            className={cn(
              "min-h-11 min-w-14 flex-1 rounded-md border px-2 text-[15px] font-semibold",
              d === openDay
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-surface",
            )}
          >
            <abbr title={days(d)} className="no-underline">
              {short(d)}
            </abbr>
          </button>
        ))}
      </div>
      <div className="md:hidden">
        <DayColumn
          id={`day-${openDay}`}
          labelledBy={`tab-${openDay}`}
          page={page}
          day={openDay}
          letter={letter}
          role="tabpanel"
        />
      </div>
      {/* Wider screens: the whole week. */}
      <div
        className="hidden gap-3 md:grid"
        style={{ gridTemplateColumns: `repeat(${page.days.length}, minmax(0, 1fr))` }}
      >
        {page.days.map((d) => (
          <div key={d} className="flex flex-col gap-2">
            <h2 className="label-caps">{days(d)}</h2>
            <DayColumn page={page} day={d} letter={letter} />
          </div>
        ))}
      </div>
    </section>
  );
}

function DayColumn({
  page,
  day: d,
  letter,
  id,
  labelledBy,
  role,
}: {
  page: Page;
  day: Day;
  letter: Page["sessions"][number]["week"];
  id?: string;
  labelledBy?: string;
  role?: "tabpanel";
}) {
  const t = useTranslations("public");
  const sessions = sessionsOf(page.sessions, d, letter);
  return (
    <div id={id} role={role} aria-labelledby={labelledBy}>
      {sessions.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border px-4 py-6 text-center text-muted-foreground">
          {t("noSession")}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {sessions.map((s) => (
            <SessionCard
              key={`${s.day}-${s.start_period}-${s.subject}-${s.week}`}
              page={page}
              session={s}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function SessionCard({ page, session: s }: { page: Page; session: PublicSession }) {
  const t = useTranslations("public");
  const kinds = useTranslations("sessionKinds");
  const start = page.periods[s.start_period];
  const end = page.periods[s.start_period + s.duration - 1];
  const accent = s.colour && isTileName(s.colour) ? tileStyle(s.colour).background : undefined;
  const ownGroup = s.audience === page.group.name || s.audience === page.subgroup?.name;
  return (
    <li
      data-session
      className="flex gap-3 rounded-lg border border-border bg-surface p-3"
      style={accent ? { borderInlineStartWidth: 6, borderInlineStartColor: accent } : undefined}
    >
      <div className="flex w-14 flex-none flex-col text-[15px] font-semibold tabular-nums">
        <span>{start ? time(start.start) : ""}</span>
        <span className="text-muted-foreground">{end ? time(end.end) : ""}</span>
      </div>
      <div className="flex min-w-0 flex-col gap-0.5">
        <p className="text-[17px] leading-snug font-bold">
          {t("session", { subject: s.subject, kind: kinds(s.kind) })}
          {s.week && (
            <span className="ms-2 inline-flex rounded-full border border-border px-2 align-middle text-[12px] font-semibold">
              {t("weekOnly", { week: s.week })}
            </span>
          )}
        </p>
        <p className="text-[15px]">{s.room}</p>
        <p className="text-[15px] text-muted-foreground">{s.teacher}</p>
        {!ownGroup && <p className="text-[14px] text-muted-foreground">{s.audience}</p>}
      </div>
    </li>
  );
}

function Changes({ page }: { page: Page }) {
  const t = useTranslations("public.changes");
  const format = useFormatter();
  const changes = page.changes;
  if (!changes) return null;
  return (
    <details
      open={changes.items.length > 0}
      className="rounded-xl border-2 border-primary/60 bg-surface p-4"
      data-changes={changes.items.length}
    >
      <summary className="cursor-pointer text-[18px] font-bold">
        {t("title")}
        <span className="ms-2 text-[14px] font-normal text-muted-foreground">
          {t("intro", {
            date: format.dateTime(new Date(changes.published_at), { dateStyle: "long" }),
          })}
        </span>
      </summary>
      {changes.items.length === 0 ? (
        <p className="mt-3 text-muted-foreground">{t("none")}</p>
      ) : (
        <ul className="mt-3 flex flex-col gap-2">
          {changes.items.map((change, i) => (
            <ChangeRow key={i} page={page} change={change} />
          ))}
        </ul>
      )}
    </details>
  );
}

function labels(change: PublicChange): ("added" | "removed" | "moved" | "room" | "teacher")[] {
  if (change.kind === "added") return ["added"];
  if (change.kind === "removed") return ["removed"];
  return [
    ...(change.moved ? (["moved"] as const) : []),
    ...(change.room_changed ? (["room"] as const) : []),
    ...(change.teacher_changed ? (["teacher"] as const) : []),
  ];
}

function ChangeRow({ page, change }: { page: Page; change: PublicChange }) {
  const t = useTranslations("public.changes");
  return (
    <li
      data-change={labels(change).join(" ")}
      className="flex flex-col gap-1.5 rounded-lg bg-surface-2 p-3"
    >
      <p className="flex flex-wrap items-center gap-2 font-semibold">
        {change.subject}
        {labels(change).map((label) => (
          <span
            key={label}
            className="rounded-full bg-primary px-2 text-[12px] text-primary-foreground"
          >
            {t(label)}
          </span>
        ))}
      </p>
      <div className="flex flex-wrap items-center gap-2 text-[15px]">
        {change.before && (
          <Placement
            page={page}
            placement={change.before}
            label={t("before")}
            struck={change.kind === "removed"}
          />
        )}
        {change.before && change.after && (
          <ArrowRight aria-hidden="true" className="size-4 text-muted-foreground rtl:rotate-180" />
        )}
        {change.after && <Placement page={page} placement={change.after} label={t("after")} />}
      </div>
    </li>
  );
}

function Placement({
  page,
  placement: p,
  label,
  struck = false,
}: {
  page: Page;
  placement: PublicPlacement;
  label: string;
  struck?: boolean;
}) {
  const days = useTranslations("days");
  const t = useTranslations("public");
  const start = page.periods[p.start_period];
  const parts = [
    `${days(p.day)} ${start ? time(start.start) : ""}`,
    p.week ? t("weekOnly", { week: p.week }) : null,
    p.room,
    p.teacher,
  ].filter(Boolean);
  return (
    <span className={cn("rounded-md bg-surface px-2 py-1", struck && "line-through")}>
      <span className="sr-only">{`${label} : `}</span>
      {parts.join(" · ")}
    </span>
  );
}

function Subscribe({ token, page }: { token: string; page: Page }) {
  const t = useTranslations("public.calendar");
  if (!page.calendar) {
    return <p className="text-[14px] text-muted-foreground">{t("none")}</p>;
  }
  const path = publicPages.calendarPath(token, page.group.id, page.subgroup?.id ?? null);
  const https = typeof window === "undefined" ? path : new URL(path, window.location.href).href;
  const webcal = https.replace(/^https?:/, "webcal:");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(https);
      toast.success(t("copied"));
    } catch {
      // No clipboard (insecure context): the link stays selectable below.
    }
  };
  return (
    <section
      aria-labelledby="subscribe"
      className="flex flex-col gap-3 rounded-xl border border-border p-4"
    >
      <h2 id="subscribe" className="text-[18px] font-bold">
        {t("title")}
      </h2>
      <p className="text-muted-foreground">{t("intro")}</p>
      <div className="flex flex-wrap gap-2">
        <Button asChild>
          <a href={webcal}>
            <CalendarPlus aria-hidden="true" />
            {t("subscribe")}
          </a>
        </Button>
        <Button type="button" variant="outline" onClick={() => void copy()}>
          <Copy aria-hidden="true" />
          {t("copy")}
        </Button>
      </div>
      <p className="text-[13px] break-all text-muted-foreground select-all">{https}</p>
    </section>
  );
}
