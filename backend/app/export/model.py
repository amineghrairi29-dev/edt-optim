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

from app.export.labels import LABELS, Labels, Locale, ViewKind
from app.export.tiles import Tile, TileName, tiles_of
from solver.models import Day, Group, Instance, Lesson, Room, Teacher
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
    optimal: bool = False
    generated_at: AwareDatetime
    colours: dict[str, TileName] = Field(
        default_factory=dict,
        description="Stored colour of each subject (the same as the screen); a subject "
        "without one gets the next free colour (tiles.complete_colours)",
    )


# --- pages -------------------------------------------------------------------------------


@dataclass(frozen=True)
class TileCell:
    subject: str
    left: str  # teacher (group and room views) or group (teacher view)
    right: str  # room (group and teacher views) or group (room view)
    tile: Tile
    span: int  # periods covered
    start: str  # "08:30"
    end: str


@dataclass(frozen=True)
class Cell:
    """A day of a period row: a tile starting here, a free slot, or covered by a tile above."""

    kind: Literal["tile", "free", "covered"]
    tile: TileCell | None = None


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
    kind: ViewKind
    id: str
    name: str
    rows: tuple[Row, ...]
    legend: tuple[LegendItem, ...]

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
    score: int | None
    optimal: bool
    pages: tuple[Page, ...] = field(default=())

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
        score=data.score,
        optimal=data.optimal,
        pages=tuple(
            _page(instance, data.assignments, request.view, i, names[i], tiles) for i in ids
        ),
    )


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
) -> Page:
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    subjects = {s.id: s.name for s in instance.subjects}
    teachers = {t.id: t.name for t in instance.teachers}
    groups = {g.id: g.name for g in instance.groups}
    rooms = {r.id: r.name for r in instance.rooms}
    grid = instance.grid
    periods = grid.periods

    def shown(a: Assignment, lesson: Lesson) -> bool:
        if kind == "group":
            return lesson.group_id == entity_id
        if kind == "teacher":
            return lesson.teacher_id == entity_id
        return a.room_id == entity_id

    starts: dict[tuple[Day, int], TileCell] = {}
    covered: set[tuple[Day, int]] = set()
    used: set[str] = set()
    for a in assignments:
        lesson = lessons.get(a.lesson_id)
        if lesson is None or not shown(a, lesson):
            continue
        span = lesson.duration
        last = min(a.start_period + span, len(periods)) - 1
        left = (
            groups.get(lesson.group_id, lesson.group_id)
            if kind == "teacher"
            else (teachers.get(lesson.teacher_id, lesson.teacher_id))
        )
        right = (
            groups.get(lesson.group_id, lesson.group_id)
            if kind == "room"
            else (rooms.get(a.room_id, a.room_id))
        )
        starts[(a.day, a.start_period)] = TileCell(
            subject=subjects.get(lesson.subject_id, lesson.subject_id),
            left=left,
            right=right,
            tile=tiles[lesson.subject_id],
            span=last - a.start_period + 1,
            start=_hhmm(periods[a.start_period].start),
            end=_hhmm(periods[last].end),
        )
        covered.update((a.day, p) for p in range(a.start_period + 1, last + 1))
        used.add(lesson.subject_id)

    rows: list[Row] = []
    for index, period in enumerate(periods):
        if index > 0 and period.starts_block:
            rows.append(Row("break"))
        cells = []
        for day in grid.days:
            if (day, index) in starts:
                cells.append(Cell("tile", starts[(day, index)]))
            elif (day, index) in covered:
                cells.append(Cell("covered"))
            else:
                cells.append(Cell("free"))
        rows.append(Row("period", _hhmm(period.start), _hhmm(period.end), tuple(cells)))

    legend = tuple(LegendItem(s.name, tiles[s.id]) for s in instance.subjects if s.id in used)
    return Page(kind, entity_id, name, tuple(rows), legend)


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
