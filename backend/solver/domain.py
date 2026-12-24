"""Candidate placements for each lesson, filtered before any solver variable is created.

Each lesson is first resolved (``Need``): the atoms its audience covers, their total
size, its one room kind, and the slots where its teacher or one of its atoms is off.

A candidate is a (day, start period, room) where one session of the lesson can go
(and, for a fortnightly session, a week of the cycle):
the session fits inside one block, the room has the lesson's room kind and holds its
whole audience, and no covered slot is closed (grid) or off for the teacher, an atom or
the room.

Without rooms (slot phase of the two-phase solve), a candidate is a (day, start period)
kept only if at least one compatible room is free on every covered slot; its ``room_id``
is ``None`` and the room is chosen afterwards.
"""

from dataclasses import dataclass

from solver.models import (
    Atom,
    Audiences,
    Day,
    Instance,
    Lesson,
    Room,
    RoomKind,
    TimeSlot,
    Week,
    lesson_room_kind,
)


@dataclass(frozen=True, slots=True)
class Candidate:
    lesson_id: str
    day: Day
    start: int
    room_id: str | None  # None in the slot phase
    periods: tuple[int, ...]  # periods covered, start .. start + duration - 1
    week: Week | None = None  # None: a weekly session; A or B: a fortnightly one

    @property
    def slots(self) -> tuple[TimeSlot, ...]:
        return tuple(TimeSlot(day=self.day, period=p) for p in self.periods)

    def weeks(self, cycle: tuple[Week, ...]) -> tuple[Week, ...]:
        """Weeks of the cycle this session is held in."""
        return cycle if self.week is None else (self.week,)


@dataclass(frozen=True, slots=True)
class Need:
    """A lesson with its audience and room kind resolved."""

    lesson: Lesson
    atoms: tuple[Atom, ...]
    size: int  # students of the whole audience
    room_kind: RoomKind
    blocked: frozenset[TimeSlot]  # closed, or off for the teacher or for one of the atoms


def resolve_needs(instance: Instance) -> dict[str, Need]:
    """Every lesson resolved, keyed by lesson id. The instance must be valid."""
    audiences = Audiences(instance)
    teachers = {t.id: t for t in instance.teachers}
    subjects = {s.id: s for s in instance.subjects}
    needs: dict[str, Need] = {}
    for lesson in instance.lessons:
        audience = audiences.resolve(lesson.audience)
        assert audience is not None, "a valid instance has no unknown audience"
        needs[lesson.id] = Need(
            lesson=lesson,
            atoms=audience.atoms,
            size=audience.size,
            room_kind=lesson_room_kind(instance, lesson, subjects[lesson.subject_id]),
            blocked=instance.grid.closed
            | teachers[lesson.teacher_id].unavailable
            | audience.unavailable,
        )
    return needs


def start_periods(instance: Instance, duration: int) -> list[int]:
    """Start periods for which ``duration`` consecutive periods stay inside one block."""
    return [block[i] for block in instance.grid.blocks for i in range(len(block) - duration + 1)]


def compatible_rooms(instance: Instance, need: Need) -> list[Room]:
    """Rooms of the lesson's kind, large enough for its audience (availability not checked)."""
    return [r for r in instance.rooms if r.kind == need.room_kind and r.capacity >= need.size]


def lesson_candidates(
    instance: Instance, need: Need, *, with_rooms: bool = True
) -> list[Candidate]:
    """Weekly candidates if the lesson has weekly sessions, then candidates in each week
    of the cycle if it has fortnightly ones."""
    lesson = need.lesson
    weeks: list[Week | None] = []
    if lesson.sessions_per_week:
        weeks.append(None)
    if lesson.fortnightly_sessions:
        weeks.extend((Week.A, Week.B))
    rooms = compatible_rooms(instance, need)
    result: list[Candidate] = []
    for week in weeks:
        for day in instance.grid.days:
            for start in start_periods(instance, lesson.duration):
                periods = tuple(range(start, start + lesson.duration))
                slots = [TimeSlot(day=day, period=p) for p in periods]
                if any(s in need.blocked for s in slots):
                    continue
                free = [r for r in rooms if not any(s in r.unavailable for s in slots)]
                if with_rooms:
                    result.extend(
                        Candidate(lesson.id, day, start, r.id, periods, week) for r in free
                    )
                elif free:
                    result.append(Candidate(lesson.id, day, start, None, periods, week))
    return result


def build_domains(
    instance: Instance, needs: dict[str, Need] | None = None, *, with_rooms: bool = True
) -> dict[str, list[Candidate]]:
    """Candidates of every lesson, keyed by lesson id."""
    if needs is None:
        needs = resolve_needs(instance)
    return {
        lesson_id: lesson_candidates(instance, need, with_rooms=with_rooms)
        for lesson_id, need in needs.items()
    }
