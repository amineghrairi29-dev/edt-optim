"""Independent checker for a timetable.

Rechecks every hard rule from the raw instance data. It deliberately shares no code with
the solver side (no OR-Tools, no ``solver.domain``): a bug in candidate filtering or in
the CP-SAT model cannot hide itself here.
"""

from collections import defaultdict
from collections.abc import Iterable
from enum import StrEnum

from solver.models import Day, FrozenModel, Instance, TimeSlot
from solver.result import Assignment


class ViolationKind(StrEnum):
    UNKNOWN_REFERENCE = "UNKNOWN_REFERENCE"
    BAD_SESSION_INDEX = "BAD_SESSION_INDEX"
    MISSING_SESSION = "MISSING_SESSION"
    DUPLICATE_SESSION = "DUPLICATE_SESSION"
    OUTSIDE_GRID = "OUTSIDE_GRID"
    CROSSES_BREAK = "CROSSES_BREAK"
    ROOM_INCOMPATIBLE = "ROOM_INCOMPATIBLE"
    UNAVAILABLE = "UNAVAILABLE"
    TEACHER_CONFLICT = "TEACHER_CONFLICT"
    GROUP_CONFLICT = "GROUP_CONFLICT"
    ROOM_CONFLICT = "ROOM_CONFLICT"
    SAME_DAY_REPEAT = "SAME_DAY_REPEAT"


class Violation(FrozenModel):
    kind: ViolationKind
    message: str


_CONFLICT_KIND = {
    "teacher": ViolationKind.TEACHER_CONFLICT,
    "group": ViolationKind.GROUP_CONFLICT,
    "room": ViolationKind.ROOM_CONFLICT,
}


def verify(instance: Instance, assignments: Iterable[Assignment]) -> list[Violation]:
    """Return every hard-constraint violation; an empty list means a valid timetable."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    teachers = {t.id: t for t in instance.teachers}
    groups = {g.id: g for g in instance.groups}
    subjects = {s.id: s for s in instance.subjects}
    rooms = {r.id: r for r in instance.rooms}
    n_periods = len(instance.grid.periods)

    violations: list[Violation] = []

    def report(kind: ViolationKind, message: str) -> None:
        violations.append(Violation(kind=kind, message=message))

    sessions: defaultdict[tuple[str, int], int] = defaultdict(int)
    days_used: defaultdict[tuple[str, Day], list[str]] = defaultdict(list)
    occupancy: defaultdict[tuple[str, str, Day, int], list[str]] = defaultdict(list)

    for a in assignments:
        label = f"{a.lesson_id}#{a.session_index}"
        lesson = lessons.get(a.lesson_id)
        room = rooms.get(a.room_id)
        if lesson is None:
            report(ViolationKind.UNKNOWN_REFERENCE, f"{label}: unknown lesson '{a.lesson_id}'")
            continue
        if room is None:
            report(ViolationKind.UNKNOWN_REFERENCE, f"{label}: unknown room '{a.room_id}'")
            continue

        sessions[(a.lesson_id, a.session_index)] += 1
        days_used[(a.lesson_id, a.day)].append(label)
        if a.session_index >= lesson.sessions_per_week:
            report(
                ViolationKind.BAD_SESSION_INDEX,
                f"{label}: lesson has only {lesson.sessions_per_week} sessions per week",
            )

        teacher = teachers[lesson.teacher_id]
        group = groups[lesson.group_id]
        subject = subjects[lesson.subject_id]
        periods = range(a.start_period, a.start_period + lesson.duration)

        if a.day not in instance.grid.days or periods.stop > n_periods:
            report(
                ViolationKind.OUTSIDE_GRID,
                f"{label}: {a.day} periods {periods.start}-{periods.stop - 1} "
                "are not all in the grid",
            )
            continue

        for p in periods[1:]:
            if instance.grid.periods[p].starts_block:
                report(
                    ViolationKind.CROSSES_BREAK,
                    f"{label}: {a.day} periods {periods.start}-{periods.stop - 1} "
                    f"span the break before period {p}",
                )

        if room.kind != subject.room_kind:
            report(
                ViolationKind.ROOM_INCOMPATIBLE,
                f"{label}: room '{room.id}' is '{room.kind}', "
                f"subject '{subject.id}' needs '{subject.room_kind}'",
            )
        if room.capacity < group.size:
            report(
                ViolationKind.ROOM_INCOMPATIBLE,
                f"{label}: room '{room.id}' capacity {room.capacity} "
                f"< group '{group.id}' size {group.size}",
            )

        for p in periods:
            slot = TimeSlot(day=a.day, period=p)
            for kind, res_id, unavailable in (
                ("teacher", teacher.id, teacher.unavailable),
                ("group", group.id, group.unavailable),
                ("room", room.id, room.unavailable),
            ):
                if slot in unavailable:
                    report(
                        ViolationKind.UNAVAILABLE,
                        f"{label}: {kind} '{res_id}' is unavailable on {a.day} period {p}",
                    )
                occupancy[(kind, res_id, a.day, p)].append(label)

    for (lesson_id, index), count in sessions.items():
        if count > 1:
            report(
                ViolationKind.DUPLICATE_SESSION,
                f"{lesson_id}#{index}: placed {count} times",
            )
    for lesson in instance.lessons:
        for index in range(lesson.sessions_per_week):
            if (lesson.id, index) not in sessions:
                report(ViolationKind.MISSING_SESSION, f"{lesson.id}#{index}: not placed")

    for (lesson_id, day), labels in days_used.items():
        if len(labels) > 1:
            report(
                ViolationKind.SAME_DAY_REPEAT,
                f"lesson '{lesson_id}' has {len(labels)} sessions on {day}: {', '.join(labels)}",
            )

    for (kind, res_id, day, p), labels in occupancy.items():
        if len(labels) > 1:
            report(
                _CONFLICT_KIND[kind],
                f"{kind} '{res_id}' has {', '.join(labels)} on {day} period {p}",
            )

    return violations
