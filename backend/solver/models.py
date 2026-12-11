"""Typed input models for the timetabling solver.

Every piece of data reaching the solver goes through these models. Field-level rules
live on each model; rules that link entities together (references, grid bounds, room
compatibility) are checked once on ``Instance``.
"""

from collections.abc import Iterable
from datetime import time
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    model_validator,
)

Id = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RoomKind = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")]


class FrozenModel(BaseModel):
    """Base for all solver data: immutable, unknown fields rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Day(StrEnum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


class TimeSlot(FrozenModel):
    """One cell of the grid: a day and the index of a period within that day."""

    day: Day
    period: int = Field(ge=0)


class Period(FrozenModel):
    """A teaching period. ``starts_block`` marks the first period after a break."""

    start: time
    end: time
    starts_block: bool = False

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end <= self.start:
            raise ValueError(f"period end {self.end} must be after start {self.start}")
        return self


class TimeGrid(FrozenModel):
    """The weekly grid: which days are worked and the periods of each day.

    Periods are split into blocks (e.g. morning / afternoon). A multi-period session
    must fit inside one block so it never spans a break.
    """

    days: tuple[Day, ...] = Field(min_length=1)
    periods: tuple[Period, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_grid(self) -> Self:
        errors: list[str] = []
        duplicates = _duplicates(self.days)
        if duplicates:
            errors.append(f"duplicate days: {', '.join(duplicates)}")
        if not self.periods[0].starts_block:
            errors.append("the first period must start a block (starts_block=true)")
        for i, (prev, nxt) in enumerate(zip(self.periods, self.periods[1:], strict=False)):
            if nxt.start < prev.end:
                errors.append(f"period {i + 1} starts before period {i} ends")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    @property
    def blocks(self) -> tuple[tuple[int, ...], ...]:
        """Period indices grouped by block, e.g. ((0, 1), (2, 3))."""
        blocks: list[list[int]] = []
        for i, period in enumerate(self.periods):
            if period.starts_block or not blocks:
                blocks.append([])
            blocks[-1].append(i)
        return tuple(tuple(b) for b in blocks)

    @property
    def max_block_size(self) -> int:
        return max(len(b) for b in self.blocks)

    def contains(self, slot: TimeSlot) -> bool:
        return slot.day in self.days and slot.period < len(self.periods)


class Teacher(FrozenModel):
    """``unavailable`` slots are forbidden; ``avoid`` slots are allowed but penalised."""

    id: Id
    name: Name
    unavailable: frozenset[TimeSlot] = frozenset()
    avoid: frozenset[TimeSlot] = frozenset()


class Room(FrozenModel):
    id: Id
    name: Name
    capacity: PositiveInt
    kind: RoomKind = "standard"
    unavailable: frozenset[TimeSlot] = frozenset()


class Group(FrozenModel):
    id: Id
    name: Name
    size: PositiveInt
    unavailable: frozenset[TimeSlot] = frozenset()


class Subject(FrozenModel):
    id: Id
    name: Name
    room_kind: RoomKind = "standard"


class Lesson(FrozenModel):
    """Weekly teaching need: a group studies a subject with a teacher.

    ``duration`` is the number of consecutive periods of each session.
    """

    id: Id
    group_id: Id
    subject_id: Id
    teacher_id: Id
    sessions_per_week: PositiveInt
    duration: PositiveInt = 1


class Weights(FrozenModel):
    """Weight of each soft criterion in the objective. 0 disables the criterion.

    Defaults are provisional (see docs/decisions.md).
    """

    group_gap: NonNegativeInt = 10  # per free period between two sessions of a group, same day
    teacher_gap: NonNegativeInt = 6  # same, for a teacher
    teacher_day: NonNegativeInt = 8  # per day a teacher has at least one session
    teacher_avoid: NonNegativeInt = 4  # per session period on a slot the teacher avoids
    lesson_spread: NonNegativeInt = 2  # per pair of sessions of a lesson on consecutive days


class Instance(FrozenModel):
    """Complete solver input."""

    grid: TimeGrid
    teachers: tuple[Teacher, ...]
    rooms: tuple[Room, ...] = Field(min_length=1)
    groups: tuple[Group, ...]
    subjects: tuple[Subject, ...]
    lessons: tuple[Lesson, ...]
    weights: Weights = Weights()

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        errors: list[str] = []

        for label, items in (
            ("teacher", self.teachers),
            ("room", self.rooms),
            ("group", self.groups),
            ("subject", self.subjects),
            ("lesson", self.lessons),
        ):
            for dup in _duplicates(item.id for item in items):
                errors.append(f"duplicate {label} id '{dup}'")

        for label, resources in (
            ("teacher", self.teachers),
            ("room", self.rooms),
            ("group", self.groups),
        ):
            for res in resources:
                for slot in _sorted_slots(res.unavailable):
                    if not self.grid.contains(slot):
                        errors.append(
                            f"{label} '{res.id}': unavailable slot {slot.day} "
                            f"period {slot.period} is outside the grid"
                        )

        for teacher in self.teachers:
            for slot in _sorted_slots(teacher.avoid):
                if not self.grid.contains(slot):
                    errors.append(
                        f"teacher '{teacher.id}': avoided slot {slot.day} "
                        f"period {slot.period} is outside the grid"
                    )
            both = _sorted_slots(teacher.avoid & teacher.unavailable)
            if both:
                listed = ", ".join(f"{s.day} period {s.period}" for s in both)
                errors.append(
                    f"teacher '{teacher.id}': slots both avoided and unavailable: {listed}"
                )

        teachers = {t.id for t in self.teachers}
        groups = {g.id: g for g in self.groups}
        subjects = {s.id: s for s in self.subjects}
        max_block = self.grid.max_block_size

        for lesson in self.lessons:
            where = f"lesson '{lesson.id}'"
            group = groups.get(lesson.group_id)
            subject = subjects.get(lesson.subject_id)
            if group is None:
                errors.append(f"{where}: unknown group '{lesson.group_id}'")
            if subject is None:
                errors.append(f"{where}: unknown subject '{lesson.subject_id}'")
            if lesson.teacher_id not in teachers:
                errors.append(f"{where}: unknown teacher '{lesson.teacher_id}'")
            if lesson.duration > max_block:
                errors.append(
                    f"{where}: duration {lesson.duration} exceeds the largest block "
                    f"({max_block} periods); a session cannot span a break"
                )
            if (
                group is not None
                and subject is not None
                and not any(
                    room.kind == subject.room_kind and room.capacity >= group.size
                    for room in self.rooms
                )
            ):
                errors.append(
                    f"{where}: no room of kind '{subject.room_kind}' with capacity >= {group.size}"
                )

        if errors:
            raise ValueError("; ".join(errors))
        return self


def _sorted_slots(slots: Iterable[TimeSlot]) -> list[TimeSlot]:
    week = list(Day)
    return sorted(slots, key=lambda s: (week.index(s.day), s.period))


def _duplicates(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    dups: list[str] = []
    for value in values:
        if value in seen and value not in dups:
            dups.append(value)
        seen.add(value)
    return dups
