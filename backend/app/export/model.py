"""What an export prints, independent of the format: one page per group, teacher or room,
with its grid (periods and break bands, days in columns), its tiles and its legend.

Pure Python (no PDF or Excel library): the PDF and the workbook are drawn from these pages,
and the tests check the content here, on any machine.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import time, timedelta, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.branding.models import PrintBranding
from app.export.labels import LABELS, Labels, Locale, ViewKind
from app.export.tiles import Tile, TileName, tiles_of
from solver.models import Day, Group, Instance, Lesson, Room, Teacher, Week
from solver.result import Assignment

ExportFormat = Literal["pdf", "xlsx"]
# Tunisia: UTC+1 all year (no daylight saving time since 2009). A fixed offset needs no
# time zone database (absent on Windows without the tzdata package).
TUNIS = timezone(timedelta(hours=1), "CET")


class ExportRequest(BaseModel):
    """What to export from a solve."""

    format: ExportFormat = Field(examples=["pdf"])
    view: ViewKind = Field(description="One page (or sheet) per group, teacher or room")
    ids: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Groups, teachers or rooms to export, in this order; null: all of them",
        examples=[["G1"]],
    )
    locale: Locale = Field(default="fr", description="Language of the document (ar: right to left)")


class ExportInput(BaseModel):
    """Everything the export task needs: it never reads the database."""

    request: ExportRequest
    establishment: str
    instance: Instance
    assignments: list[Assignment]
    score: int | None = None
    weeks: int = Field(default=1, ge=1, le=2, description="2: the score covers weeks A and B")
    optimal: bool = False
    generated_at: AwareDatetime
    colours: dict[str, TileName] = Field(
        default_factory=dict,
        description="Stored colour of each subject (the same as the screen); a subject "
        "without one gets the next free colour (tiles.complete_colours)",
    )
    branding: PrintBranding = Field(
        default_factory=PrintBranding, description="The establishment's charter (print theme)"
    )


# --- pages -------------------------------------------------------------------------------


@dataclass(frozen=True)
class TileCell:
    subject: str
    left: str  # teacher (group and room views) or audience (teacher view)
    right: str  # room (group and teacher views) or audience (room view)
    tile: Tile
    span: int  # periods covered
    start: str  # "08:30"
    end: str
    kind: str = "TD"  # session kind: C, TD, TP, CI
    width: int = 1  # lanes covered (a group's lecture spans its subgroups' lanes)
    week: Week | None = None  # held every other week, on this week
    week_label: str = ""  # "Q · sem. A"


@dataclass(frozen=True)
class Cell:
    """A lane of a day in a period row: a tile starting here, a free slot, or covered by a
    tile above or beside.

    ``split``: sessions held every other week share the cell, week A on the top half and
    week B below (either may be None: free that week). ``span`` and ``width`` are then the
    cell's, covering both."""

    kind: Literal["tile", "free", "covered", "split"]
    tile: TileCell | None = None
    split: tuple[TileCell | None, TileCell | None] | None = None
    span: int = 1
    width: int = 1


@dataclass(frozen=True)
class Row:
    kind: Literal["period", "break"]
    start: str = ""
    end: str = ""
    cells: tuple[Cell, ...] = ()


@dataclass(frozen=True)
class LegendItem:
    subject: str
    tile: Tile


@dataclass(frozen=True)
class Page:
    """``lanes``: columns per day. A group split into subgroups gets one per subgroup, so
    A and B sit side by side; its own and its section's sessions span them all. Row cells
    are day by day, then lane by lane."""

    kind: ViewKind
    id: str
    name: str
    rows: tuple[Row, ...]
    legend: tuple[LegendItem, ...]
    lanes: int = 1

    @property
    def periods(self) -> int:
        return sum(1 for r in self.rows if r.kind == "period")


@dataclass(frozen=True)
class Document:
    establishment: str
    labels: Labels
    locale: Locale
    kind: ViewKind
    days: tuple[str, ...]  # day names, in grid order
    generated: str  # "Généré le 12/12/2026 14:30"
    score: str | None  # per week for a two-week cycle: "2579,5 par semaine"
    optimal: bool
    pages: tuple[Page, ...] = field(default=())
    branding: PrintBranding = field(default_factory=PrintBranding)

    @property
    def subtitle(self) -> str:
        return self.labels.kinds[self.kind]


def entity_ids(instance: Instance, kind: ViewKind) -> list[str]:
    return [item.id for item in _entities(instance, kind)]


def build_document(data: ExportInput) -> Document:
    request = data.request
    instance = data.instance
    labels = LABELS[request.locale]
    names = {item.id: item.name or item.id for item in _entities(instance, request.view)}
    tiles = tiles_of((s.id for s in instance.subjects), data.colours)  # the same on every page
    ids = list(dict.fromkeys(request.ids)) if request.ids else list(names)
    unknown = [i for i in ids if i not in names]
    if unknown:
        raise ValueError(f"unknown {request.view} ids: {', '.join(unknown)}")
    return Document(
        establishment=data.establishment,
        labels=labels,
        locale=request.locale,
        kind=request.view,
        days=tuple(labels.days[d] for d in instance.grid.days),
        generated=labels.generated_on(data.generated_at.astimezone(TUNIS)),
        score=_score(data.score, data.weeks, labels),
        optimal=data.optimal,
        pages=tuple(
            _page(instance, data.assignments, request.view, i, names[i], tiles, labels) for i in ids
        ),
        branding=data.branding,
    )


def _score(total: int | None, weeks: int, labels: Labels) -> str | None:
    """The score as on screen: per week once there are two (one decimal, decimal comma)."""
    if total is None:
        return None
    if weeks == 1:
        return str(total)
    value = total / weeks
    shown = str(int(value)) if value.is_integer() else f"{value:.1f}".replace(".", ",")
    return f"{shown} {labels.per_week}"


def _entities(instance: Instance, kind: ViewKind) -> Sequence[Group | Teacher | Room]:
    if kind == "group":
        return instance.groups
    return instance.teachers if kind == "teacher" else instance.rooms


def _page(
    instance: Instance,
    assignments: Sequence[Assignment],
    kind: ViewKind,
    entity_id: str,
    name: str,
    tiles: dict[str, Tile],
    labels: Labels,
) -> Page:
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    subjects = {s.id: s.name for s in instance.subjects}
    teachers = {t.id: t.name for t in instance.teachers}
    audiences = {
        "section": {c.id: c.name for c in instance.sections},
        "group": {g.id: g.name for g in instance.groups},
        "subgroup": {u.id: u.name for u in instance.subgroups},
    }
    rooms = {r.id: r.name for r in instance.rooms}
    grid = instance.grid
    periods = grid.periods
    group = next((g for g in instance.groups if g.id == entity_id), None)
    subs = [u.id for u in instance.subgroups if group is not None and u.group_id == group.id]
    lanes = len(subs) if kind == "group" and len(subs) > 1 else 1

    def shown(a: Assignment, lesson: Lesson) -> bool:
        if kind == "group":
            return (
                lesson.group_id == entity_id
                or (group is not None and lesson.section_id == group.section_id)
                or lesson.subgroup_id in subs
            )
        if kind == "teacher":
            return lesson.teacher_id == entity_id
        return a.room_id == entity_id

    def audience_name(lesson: Lesson) -> str:
        level, ident = lesson.audience
        return audiences[level].get(ident, ident)

    starts: dict[tuple[Day, int, int], TileCell] = {}
    covered: set[tuple[Day, int, int]] = set()
    used: set[str] = set()
    alternating: list[tuple[Day, int, int, TileCell]] = []  # day, first period, lane, tile
    for a in assignments:
        lesson = lessons.get(a.lesson_id)
        if lesson is None or not shown(a, lesson):
            continue
        span = lesson.duration
        last = min(a.start_period + span, len(periods)) - 1
        audience = audience_name(lesson)
        teacher = teachers.get(lesson.teacher_id, lesson.teacher_id)
        if kind == "teacher":
            left = audience
        elif kind == "group" and lesson.group_id != entity_id:
            left = f"{audience} · {teacher}"  # a lecture of the section, a subgroup's session
        else:
            left = teacher
        right = audience if kind == "room" else rooms.get(a.room_id, a.room_id)
        lane, width = (
            (subs.index(lesson.subgroup_id), 1)
            if lanes > 1 and lesson.subgroup_id in subs
            else (0, lanes)
        )
        cell = TileCell(
            subject=subjects.get(lesson.subject_id, lesson.subject_id),
            left=left,
            right=right,
            tile=tiles[lesson.subject_id],
            span=last - a.start_period + 1,
            start=_hhmm(periods[a.start_period].start),
            end=_hhmm(periods[last].end),
            kind=lesson.kind.value,
            width=width,
            week=a.week,
            week_label=labels.weeks[a.week] if a.week else "",
        )
        used.add(lesson.subject_id)
        if a.week is not None:
            alternating.append((a.day, a.start_period, lane, cell))
            continue
        starts[(a.day, a.start_period, lane)] = cell
        covered.update(
            (a.day, p, k)
            for p in range(a.start_period, last + 1)
            for k in range(lane, lane + width)
            if (p, k) != (a.start_period, lane)
        )
    splits = _splits(alternating)
    for (day, first, lane), split in splits.items():
        covered.update(
            (day, p, k)
            for p in range(first, first + split.span)
            for k in range(lane, lane + split.width)
            if (p, k) != (first, lane)
        )

    rows: list[Row] = []
    for index, period in enumerate(periods):
        if index > 0 and period.starts_block:
            rows.append(Row("break"))
        cells = []
        for day in grid.days:
            for lane in range(lanes):
                if (day, index, lane) in starts:
                    cells.append(Cell("tile", starts[(day, index, lane)]))
                elif (day, index, lane) in splits:
                    cells.append(splits[(day, index, lane)])
                elif (day, index, lane) in covered:
                    cells.append(Cell("covered"))
                else:
                    cells.append(Cell("free"))
        rows.append(Row("period", _hhmm(period.start), _hhmm(period.end), tuple(cells)))

    legend = tuple(LegendItem(s.name, tiles[s.id]) for s in instance.subjects if s.id in used)
    return Page(kind, entity_id, name, tuple(rows), legend, lanes)


def _splits(alternating: list[tuple[Day, int, int, TileCell]]) -> dict[tuple[Day, int, int], Cell]:
    """Cells shared by sessions held every other week. Week A and week B sessions that
    overlap (periods and lanes) share one cell, from its first period and lane to the last
    ones of either: each keeps its own times on its tile."""
    groups: list[tuple[Day, int, int, int, int, list[TileCell]]] = []  # day, p0, p1, k0, k1
    for day, period, lane, cell in sorted(alternating, key=lambda x: (x[1], x[2])):
        p1, k1 = period + cell.span - 1, lane + cell.width - 1
        for i, (d, q0, q1, j0, j1, members) in enumerate(groups):
            if d == day and period <= q1 and q0 <= p1 and lane <= j1 and j0 <= k1:
                members.append(cell)
                groups[i] = (d, min(q0, period), max(q1, p1), min(j0, lane), max(j1, k1), members)
                break
        else:
            groups.append((day, period, p1, lane, k1, [cell]))
    cells: dict[tuple[Day, int, int], Cell] = {}
    for day, p0, p1, k0, k1, members in groups:
        week_a = next((c for c in members if c.week is Week.A), None)
        week_b = next((c for c in members if c.week is Week.B), None)
        cells[(day, p0, k0)] = Cell(
            "split", split=(week_a, week_b), span=p1 - p0 + 1, width=k1 - k0 + 1
        )
    return cells


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def file_name(request: ExportRequest) -> str:
    """ASCII file name (ids are ASCII): edt-groupe-G1.pdf, edt-groupes.xlsx..."""
    words = {"group": "groupe", "teacher": "enseignant", "room": "salle"}
    word = words[request.view]
    ids = list(dict.fromkeys(request.ids or []))
    stem = f"edt-{word}-{ids[0]}" if len(ids) == 1 else f"edt-{word}s"
    suffix = "-ar" if request.locale == "ar" else ""
    return f"{stem}{suffix}.{request.format}"
