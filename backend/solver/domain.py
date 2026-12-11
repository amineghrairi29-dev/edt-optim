"""Candidate placements for each lesson, filtered before any solver variable is created.

A candidate is a (day, start period, room) where one session of the lesson can go:
the session fits inside one block, the room matches the subject's kind and the group's
size, and no covered slot is unavailable for the teacher, the group or the room.

Without rooms (slot phase of the two-phase solve), a candidate is a (day, start period)
kept only if at least one compatible room is free on every covered slot; its ``room_id``
is ``None`` and the room is chosen afterwards.
"""

from dataclasses import dataclass

from solver.models import Day, Instance, Lesson, Room, TimeSlot


@dataclass(frozen=True, slots=True)
class Candidate:
    lesson_id: str
    day: Day
    start: int
    room_id: str | None  # None in the slot phase
    periods: tuple[int, ...]  # periods covered, start .. start + duration - 1

    @property
    def slots(self) -> tuple[TimeSlot, ...]:
        return tuple(TimeSlot(day=self.day, period=p) for p in self.periods)


def start_periods(instance: Instance, duration: int) -> list[int]:
    """Start periods for which ``duration`` consecutive periods stay inside one block."""
    return [block[i] for block in instance.grid.blocks for i in range(len(block) - duration + 1)]


def compatible_rooms(instance: Instance, lesson: Lesson) -> list[Room]:
    """Rooms of the subject's kind, large enough for the group (availability not checked)."""
    group = next(g for g in instance.groups if g.id == lesson.group_id)
    subject = next(s for s in instance.subjects if s.id == lesson.subject_id)
    return [r for r in instance.rooms if r.kind == subject.room_kind and r.capacity >= group.size]


def lesson_candidates(
    instance: Instance, lesson: Lesson, *, with_rooms: bool = True
) -> list[Candidate]:
    teacher = next(t for t in instance.teachers if t.id == lesson.teacher_id)
    group = next(g for g in instance.groups if g.id == lesson.group_id)
    rooms = compatible_rooms(instance, lesson)
    blocked = teacher.unavailable | group.unavailable

    result: list[Candidate] = []
    for day in instance.grid.days:
        for start in start_periods(instance, lesson.duration):
            periods = tuple(range(start, start + lesson.duration))
            slots = [TimeSlot(day=day, period=p) for p in periods]
            if any(s in blocked for s in slots):
                continue
            free = [r for r in rooms if not any(s in r.unavailable for s in slots)]
            if with_rooms:
                result.extend(Candidate(lesson.id, day, start, r.id, periods) for r in free)
            elif free:
                result.append(Candidate(lesson.id, day, start, None, periods))
    return result


def build_domains(instance: Instance, *, with_rooms: bool = True) -> dict[str, list[Candidate]]:
    """Candidates of every lesson, keyed by lesson id."""
    return {
        lesson.id: lesson_candidates(instance, lesson, with_rooms=with_rooms)
        for lesson in instance.lessons
    }
