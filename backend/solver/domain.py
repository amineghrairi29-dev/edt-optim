"""Candidate placements for each lesson, filtered before any solver variable is created.

A candidate is a (day, start period, room) where one session of the lesson can go:
the session fits inside one block, the room matches the subject's kind and the group's
size, and no covered slot is unavailable for the teacher, the group or the room.
"""

from dataclasses import dataclass

from solver.models import Day, Instance, Lesson, TimeSlot


@dataclass(frozen=True, slots=True)
class Candidate:
    lesson_id: str
    day: Day
    start: int
    room_id: str
    periods: tuple[int, ...]  # periods covered, start .. start + duration - 1


def start_periods(instance: Instance, duration: int) -> list[int]:
    """Start periods for which ``duration`` consecutive periods stay inside one block."""
    return [block[i] for block in instance.grid.blocks for i in range(len(block) - duration + 1)]


def lesson_candidates(instance: Instance, lesson: Lesson) -> list[Candidate]:
    teacher = next(t for t in instance.teachers if t.id == lesson.teacher_id)
    group = next(g for g in instance.groups if g.id == lesson.group_id)
    subject = next(s for s in instance.subjects if s.id == lesson.subject_id)
    rooms = [r for r in instance.rooms if r.kind == subject.room_kind and r.capacity >= group.size]
    blocked = teacher.unavailable | group.unavailable

    result: list[Candidate] = []
    for day in instance.grid.days:
        for start in start_periods(instance, lesson.duration):
            periods = tuple(range(start, start + lesson.duration))
            slots = [TimeSlot(day=day, period=p) for p in periods]
            if any(s in blocked for s in slots):
                continue
            for room in rooms:
                if any(s in room.unavailable for s in slots):
                    continue
                result.append(Candidate(lesson.id, day, start, room.id, periods))
    return result


def build_domains(instance: Instance) -> dict[str, list[Candidate]]:
    """Candidates of every lesson, keyed by lesson id."""
    return {lesson.id: lesson_candidates(instance, lesson) for lesson in instance.lessons}
