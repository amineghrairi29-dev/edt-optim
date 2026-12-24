"use client";

import { useTranslations } from "next-intl";
import type { CSSProperties, ReactNode } from "react";

import type { Day, Instance, Lesson, Week } from "@/api/client";
import { completeColours, tileStyle, type StoredColours, type TileName } from "@/lib/tiles";
import {
  durationOf,
  gridRows,
  hhmm,
  laneOf,
  namesOf,
  periodLines,
  timetableIndex,
  type Names,
  type Placement,
  type View,
} from "@/lib/timetable";
import { cn } from "@/lib/utils";

/** A session on the grid, with a key that stays the same while it moves. */
export type GridTile = Placement & { key: string };

/** Sessions (by `sessionKey`) and an optional free slot to point out. */
export type Highlight = { sessions: ReadonlySet<string>; slot?: { day: Day; period: number } };

type TileRender = (tile: GridTile, content: ReactNode, style: CSSProperties) => ReactNode;

/**
 * The Zellige grid: days in columns, periods in rows, a break band between blocks. A double
 * session spans its periods (and the gap between them). In Arabic the grid follows `dir`, so
 * the days read from right to left.
 */
export function TimetableGrid({
  instance,
  view,
  label,
  tiles,
  colours,
  highlight = null,
  overlay,
  wrapTiles = (children) => children,
  renderTile = (tile, content, style) => (
    <li key={tile.key} style={style} className="list-none">
      {content}
    </li>
  ),
}: {
  instance: Instance;
  view: View;
  label: string;
  tiles: readonly GridTile[];
  /** Stored subject colours (the same as the PDF and the Excel export). */
  colours: StoredColours | undefined;
  highlight?: Highlight | null;
  /** A message over the grid (rooms not assigned yet, nothing to show). */
  overlay?: ReactNode;
  /** How a tile is mounted (the animated grid wraps it in a motion element). */
  renderTile?: TileRender;
  /** Around the list of tiles (the animated grid puts AnimatePresence there). */
  wrapTiles?: (children: ReactNode) => ReactNode;
}) {
  const t = useTranslations("timetable.grid");
  const days = useTranslations("days");
  const { grid } = instance;
  const rows = gridRows(grid);
  const lines = periodLines(rows);
  const index = timetableIndex(instance);
  const { lessons } = index;
  const names = namesOf(instance);
  const subjectColours = completeColours(
    instance.subjects.map((s) => s.id),
    colours,
  );

  return (
    <div
      role="group"
      aria-label={label}
      className="relative grid gap-2 overflow-x-auto"
      style={{
        gridTemplateColumns: `minmax(4.5rem, auto) repeat(${grid.days.length}, minmax(8.5rem, 1fr))`,
        gridTemplateRows: `auto ${rows.map((r) => (r.kind === "break" ? "2rem" : "minmax(4.75rem, auto)")).join(" ")}`,
      }}
    >
      {grid.days.map((day, column) => (
        <div
          key={day}
          aria-hidden="true"
          className="label-caps self-end pb-1 text-center"
          style={{ gridColumn: column + 2, gridRow: 1 }}
        >
          {days(day)}
        </div>
      ))}

      {rows.map((row, index) => {
        const line = index + 2;
        if (row.kind === "break") {
          return (
            <div
              key={`break-${row.beforePeriod}`}
              aria-hidden="true"
              className="flex items-center justify-center gap-2 rounded-md bg-surface text-[11.5px] font-semibold tracking-[0.12em] text-muted-foreground uppercase"
              style={{ gridColumn: "1 / -1", gridRow: line }}
            >
              <span className="diamond size-1.5 opacity-60" />
              {t("break")}
            </div>
          );
        }
        const period = grid.periods[row.period];
        return (
          <div
            key={`time-${row.period}`}
            aria-hidden="true"
            className="flex flex-col justify-center text-[13px] text-muted-foreground tabular-nums"
            style={{ gridColumn: 1, gridRow: line }}
          >
            <span>{period ? hhmm(period.start) : ""}</span>
            <span className="opacity-75">{period ? hhmm(period.end) : ""}</span>
          </div>
        );
      })}

      {grid.days.flatMap((day, column) =>
        [...lines].map(([period, line]) => {
          const pointed = highlight?.slot?.day === day && highlight.slot.period === period;
          const closed = grid.closed?.some((s) => s.day === day && s.period === period);
          return (
            <div
              key={`cell-${day}-${period}`}
              data-slot-cell={`${day}-${period}`}
              data-closed={closed || undefined}
              aria-hidden={!pointed}
              className={cn(
                "rounded-md border border-dashed border-border",
                closed && "flex items-center justify-center border-transparent bg-muted",
                pointed && "flex items-center justify-center border-2 border-primary bg-primary/10",
              )}
              style={{ gridColumn: column + 2, gridRow: line }}
            >
              {pointed ? (
                <span className="label-caps text-primary" role="note">
                  {t("gap")}
                </span>
              ) : (
                closed && <span className="label-caps text-muted-foreground">{t("closed")}</span>
              )}
            </div>
          );
        }),
      )}

      <ul aria-label={label} className="contents">
        {wrapTiles(
          tiles.map((tile) => {
            const lesson = lessons.get(tile.lessonId);
            const line = lines.get(tile.start);
            const column = grid.days.indexOf(tile.day);
            if (!lesson || line === undefined || column < 0) return null;
            const lane = laneOf(index, lesson, view);
            // Subgroups side by side: each lane a share of the day column, 0.25rem apart.
            const share = lane && `((100% - ${(lane.count - 1) * 0.25}rem) / ${lane.count})`;
            const style: CSSProperties = {
              gridColumn: column + 2,
              gridRow: `${line} / span ${durationOf(lesson)}`,
              ...(lane && {
                width: `calc(${share})`,
                justifySelf: "start",
                marginInlineStart: `calc(${lane.index} * (${share} + 0.25rem))`,
              }),
              // Every other week: week A on the top half of its cells, week B below, so
              // the two alternating sessions share the cell (as on a printed timetable).
              ...(tile.week && {
                height: "calc(50% - 0.125rem)",
                alignSelf: tile.week === "A" ? "start" : "end",
              }),
            };
            const first = grid.periods[tile.start];
            const last = grid.periods[tile.start + durationOf(lesson) - 1];
            const content = (
              <TileFace
                tile={tile}
                time={{ start: first ? hhmm(first.start) : "", end: last ? hhmm(last.end) : "" }}
                lesson={lesson}
                view={view}
                names={names}
                colour={subjectColours.get(lesson.subject_id) ?? "cobalt"}
                dimmed={highlight !== null && !highlight.sessions.has(sessionKeyOf(tile))}
                highlighted={highlight?.sessions.has(sessionKeyOf(tile)) ?? false}
              />
            );
            return renderTile(tile, content, style);
          }),
        )}
      </ul>

      {overlay && (
        <div
          role="status"
          className="pointer-events-none z-10 flex items-center justify-center p-6"
          style={{ gridColumn: "2 / -1", gridRow: "2 / -1" }}
        >
          <p className="rounded-xl border border-border bg-surface px-5 py-3 text-center text-pretty shadow-lg">
            {overlay}
          </p>
        </div>
      )}
    </div>
  );
}

const sessionKeyOf = (tile: Placement) => `${tile.lessonId}#${tile.sessionIndex}`;

/** A and B, or أ and ب in Arabic. */
export function useWeekLetter() {
  const t = useTranslations("rhythm.letter");
  return (week: Week) => t(week);
}

function TileFace({
  tile,
  time,
  lesson,
  view,
  names,
  colour,
  dimmed,
  highlighted,
}: {
  tile: GridTile;
  time: { start: string; end: string };
  lesson: Pick<
    Lesson,
    "subject_id" | "teacher_id" | "section_id" | "group_id" | "subgroup_id" | "kind"
  >;
  view: View;
  names: Names;
  colour: TileName;
  dimmed: boolean;
  highlighted: boolean;
}) {
  const t = useTranslations("timetable.grid");
  const tr = useTranslations("rhythm");
  const days = useTranslations("days");
  const weekLetter = useWeekLetter();
  const subject = names.subject(lesson.subject_id);
  // Who is with whom: the side that is not the current view.
  const audience = names.audience(lesson);
  const left = view.kind === "teacher" ? audience : names.teacher(lesson.teacher_id);
  const room = tile.roomId === null ? null : names.room(tile.roomId);
  const right = view.kind === "room" ? audience : room;
  // In a group view, a lecture of the section or a subgroup's session names its audience.
  const shared = view.kind === "group" && lesson.group_id !== view.id ? audience : null;
  const kind = lesson.kind ?? "TD";
  const week = tile.week ? tr("week", { week: weekLetter(tile.week) }) : null;
  const details = [kind, week, shared, left, right ?? t("roomPending")].filter(Boolean).join(", ");

  return (
    <article
      data-tile={sessionKeyOf(tile)}
      data-highlighted={highlighted || undefined}
      aria-label={t("tile", {
        day: days(tile.day),
        start: time.start,
        end: time.end,
        subject,
        details,
      })}
      className={cn(
        "relative flex h-full flex-col justify-between rounded-md transition-opacity",
        // Half a cell (every other week): two compact lines.
        week ? "min-h-0 gap-0.5 overflow-hidden px-2 py-1" : "min-h-[4.75rem] gap-1 p-2.5",
        dimmed && "opacity-35",
        highlighted && "ring-[3px] ring-primary ring-offset-2 ring-offset-background",
      )}
      style={tileStyle(colour)}
    >
      {week ? (
        <>
          <span className="flex min-w-0 items-center gap-1.5 text-[13px] leading-tight">
            <span className="min-w-0 truncate font-bold">{subject}</span>
            <span
              data-week={tile.week}
              className="shrink-0 rounded-sm bg-black/80 px-1 text-[11px] font-bold tracking-wide whitespace-nowrap text-white"
            >
              {week}
            </span>
          </span>
          <span className="flex min-w-0 items-baseline gap-1.5 text-[12px] leading-tight">
            <span className="shrink-0 font-bold">{kind}</span>
            <span className="min-w-0 truncate">{shared ?? left}</span>
            <span
              className={cn("ms-auto shrink-0", right === null ? "italic opacity-80" : "font-bold")}
            >
              {right ?? t("roomPending")}
            </span>
          </span>
        </>
      ) : (
        <WeeklyFace subject={subject} kind={kind} shared={shared} left={left} right={right} />
      )}
    </article>
  );
}

function WeeklyFace({
  subject,
  kind,
  shared,
  left,
  right,
}: {
  subject: string;
  kind: string;
  shared: string | null;
  left: string;
  right: string | null;
}) {
  const t = useTranslations("timetable.grid");
  return (
    <>
      <span aria-hidden="true" className="diamond absolute end-2 top-2 size-1.5 opacity-40" />
      <span className="pe-4 text-[15px] leading-tight font-bold break-words hyphens-auto">
        {subject}
      </span>
      <span className="flex flex-wrap items-center gap-1 text-[12px] leading-tight">
        <span className="rounded-sm bg-black/10 px-1 font-bold tracking-wide">{kind}</span>
        {shared && <span className="min-w-0 break-words opacity-90">{shared}</span>}
      </span>
      <span className="flex flex-wrap items-end justify-between gap-x-2 gap-y-0.5 text-[13px] leading-tight">
        <span className="min-w-0 break-words">{left}</span>
        {right === null ? (
          <span className="ms-auto italic opacity-80">{t("roomPending")}</span>
        ) : (
          <span className="ms-auto font-bold">{right}</span>
        )}
      </span>
    </>
  );
}
