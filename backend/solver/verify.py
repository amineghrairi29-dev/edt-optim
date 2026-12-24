"""Independent checker for a timetable.

Rechecks every hard rule from the raw instance data. It deliberately shares no code with
the solver side (no OR-Tools, no ``solver.domain``, not even the audience resolution of
``solver.models``): a bug in candidate filtering, in the audience expansion or in the
CP-SAT model cannot hide itself here. ``score`` reuses the expansion written here.

Weeks: once a lesson has fortnightly sessions, the cycle has two weeks, A and B. A weekly
session (``week`` None) is held in both, a fortnightly one only in its week: conflicts and
repeats on a day are checked in each week of the cycle.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from solver.models import Day, FrozenModel, Instance, Lesson, SessionKind, TimeSlot, Week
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
    CLOSED_SLOT = "CLOSED_SLOT"
    TEACHER_CONFLICT = "TEACHER_CONFLICT"
    GROUP_CONFLICT = "GROUP_CONFLICT"
    ROOM_CONFLICT = "ROOM_CONFLICT"
    SAME_DAY_REPEAT = "SAME_DAY_REPEAT"
    BAD_WEEK = "BAD_WEEK"


class Violation(FrozenModel):
    kind: ViolationKind
    message: str


_CONFLICT_KIND = {
    "teacher": ViolationKind.TEACHER_CONFLICT,
    "group": ViolationKind.GROUP_CONFLICT,  # a group without subgroups
    "subgroup": ViolationKind.GROUP_CONFLICT,
    "room": ViolationKind.ROOM_CONFLICT,
}


type Node = tuple[str, str]  # ("section" | "group" | "subgroup", id)


@dataclass(frozen=True)
class Reach:
    """What a lesson's audience reaches, recomputed from the raw data.

    ``atoms``: the smallest units it covers, ("group", id) for a group without subgroups,
    else ("subgroup", id), with their sizes. ``nodes``: every section, group and subgroup
    whose availability matters (the audience, everything below it and its ancestors).
    """

    atoms: dict[Node, int] = field(default_factory=dict)
    nodes: list[tuple[Node, frozenset[TimeSlot]]] = field(default_factory=list)

    @property
    def size(self) -> int:
        return sum(self.atoms.values())


def reach(instance: Instance) -> dict[str, Reach]:
    """The reach of every lesson whose audience exists, keyed by lesson id."""
    sections = {s.id: s for s in instance.sections}
    groups = {g.id: g for g in instance.groups}
    subgroups = {s.id: s for s in instance.subgroups}

    def section_of(group_id: str) -> list[tuple[Node, frozenset[TimeSlot]]]:
        section_id = groups[group_id].section_id
        if section_id not in sections:
            return []
        return [(("section", section_id), sections[section_id].unavailable)]

    def below_group(group_id: str, out: Reach) -> None:
        group = groups[group_id]
        out.nodes.append((("group", group.id), group.unavailable))
        subs = [s for s in instance.subgroups if s.group_id == group.id]
        if not subs:
            out.atoms[("group", group.id)] = group.size or 0
        for sub in subs:
            out.nodes.append((("subgroup", sub.id), sub.unavailable))
            out.atoms[("subgroup", sub.id)] = sub.size

    result: dict[str, Reach] = {}
    for lesson in instance.lessons:
        out = Reach()
        if lesson.section_id is not None:
            if lesson.section_id not in sections:
                continue
            out.nodes.append(
                (("section", lesson.section_id), sections[lesson.section_id].unavailable)
            )
            for group in instance.groups:
                if group.section_id == lesson.section_id:
                    below_group(group.id, out)
        elif lesson.group_id is not None:
            if lesson.group_id not in groups:
                continue
            out.nodes.extend(section_of(lesson.group_id))
            below_group(lesson.group_id, out)
        else:
            sub = subgroups.get(lesson.subgroup_id or "")
            if sub is None:
                continue
            if sub.group_id in groups:
                out.nodes.extend(section_of(sub.group_id))
                out.nodes.append((("group", sub.group_id), groups[sub.group_id].unavailable))
            out.nodes.append((("subgroup", sub.id), sub.unavailable))
            out.atoms[("subgroup", sub.id)] = sub.size
        result[lesson.id] = out
    return result


def room_kind(instance: Instance, lesson: Lesson) -> str:
    """The room kind a lesson needs: lesson, subject per kind, subject, establishment."""
    subject = next(s for s in instance.subjects if s.id == lesson.subject_id)
    by_kind = {
        SessionKind.C: (subject.room_kinds.C, instance.session_room_kinds.C),
        SessionKind.TD: (subject.room_kinds.TD, instance.session_room_kinds.TD),
        SessionKind.TP: (subject.room_kinds.TP, instance.session_room_kinds.TP),
        SessionKind.CI: (subject.room_kinds.CI, instance.session_room_kinds.CI),
    }
    for_kind, default = by_kind[lesson.kind]
    for choice in (lesson.room_kind, for_kind, subject.room_kind):
        if choice is not None:
            return choice
    return default


def cycle_of(instance: Instance) -> tuple[Week, ...]:
    """Weeks of the cycle, recomputed from the raw data: A and B once a lesson has
    fortnightly sessions, else only A."""
    if any(lesson.fortnightly_sessions > 0 for lesson in instance.lessons):
        return (Week.A, Week.B)
    return (Week.A,)


def label_of(a: Assignment) -> str:
    return f"{a.lesson_id}#{a.session_index}" + (f" (week {a.week})" if a.week else "")


def verify(instance: Instance, assignments: Iterable[Assignment]) -> list[Violation]:
    """Return every hard-constraint violation; an empty list means a valid timetable."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    teachers = {t.id: t for t in instance.teachers}
    rooms = {r.id: r for r in instance.rooms}
    reaches = reach(instance)
    kinds = {lesson.id: room_kind(instance, lesson) for lesson in instance.lessons}
    n_periods = len(instance.grid.periods)
    cycle = cycle_of(instance)

    violations: list[Violation] = []

    def report(kind: ViolationKind, message: str) -> None:
        violations.append(Violation(kind=kind, message=message))

    sessions: defaultdict[tuple[str, int], int] = defaultdict(int)
    days_used: defaultdict[tuple[str, Week, Day], list[str]] = defaultdict(list)
    occupancy: defaultdict[tuple[str, str, Week, Day, int], list[str]] = defaultdict(list)

    for a in assignments:
        label = label_of(a)
        lesson = lessons.get(a.lesson_id)
        room = rooms.get(a.room_id)
        if lesson is None:
            report(ViolationKind.UNKNOWN_REFERENCE, f"{label}: unknown lesson '{a.lesson_id}'")
            continue
        if room is None:
            report(ViolationKind.UNKNOWN_REFERENCE, f"{label}: unknown room '{a.room_id}'")
            continue

        sessions[(a.lesson_id, a.session_index)] += 1
        total = lesson.sessions_per_week + lesson.fortnightly_sessions
        if a.session_index >= total:
            detail = (
                f"{total} sessions ({lesson.sessions_per_week} weekly, "
                f"{lesson.fortnightly_sessions} fortnightly)"
                if lesson.fortnightly_sessions
                else f"{total} sessions per week"
            )
            report(ViolationKind.BAD_SESSION_INDEX, f"{label}: lesson has only {detail}")
        elif a.session_index < lesson.sessions_per_week and a.week is not None:
            report(ViolationKind.BAD_WEEK, f"{label}: a weekly session is held in every week")
        elif a.session_index >= lesson.sessions_per_week and a.week is None:
            report(ViolationKind.BAD_WEEK, f"{label}: a fortnightly session needs its week")
        weeks = cycle if a.week is None else (a.week,)
        for week in weeks:
            days_used[(a.lesson_id, week, a.day)].append(label)

        teacher = teachers[lesson.teacher_id]
        audience = reaches[lesson.id]
        kind = kinds[lesson.id]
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

        if room.kind != kind:
            report(
                ViolationKind.ROOM_INCOMPATIBLE,
                f"{label}: room '{room.id}' is '{room.kind}', the lesson needs '{kind}'",
            )
        if room.capacity < audience.size:
            report(
                ViolationKind.ROOM_INCOMPATIBLE,
                f"{label}: room '{room.id}' capacity {room.capacity} "
                f"< audience size {audience.size}",
            )

        for p in periods:
            slot = TimeSlot(day=a.day, period=p)
            if slot in instance.grid.closed:
                report(
                    ViolationKind.CLOSED_SLOT,
                    f"{label}: the establishment is closed on {a.day} period {p}",
                )
            for (level, res_id), unavailable in (
                (("teacher", teacher.id), teacher.unavailable),
                (("room", room.id), room.unavailable),
                *audience.nodes,
            ):
                if slot in unavailable:
                    report(
                        ViolationKind.UNAVAILABLE,
                        f"{label}: {level} '{res_id}' is unavailable on {a.day} period {p}",
                    )
            for level, res_id in (("teacher", teacher.id), ("room", room.id), *audience.atoms):
                for week in weeks:
                    occupancy[(level, res_id, week, a.day, p)].append(label)

    for (lesson_id, index), count in sessions.items():
        if count > 1:
            report(
                ViolationKind.DUPLICATE_SESSION,
                f"{lesson_id}#{index}: placed {count} times",
            )
    for lesson in instance.lessons:
        for index in range(lesson.sessions_per_week + lesson.fortnightly_sessions):
            if (lesson.id, index) not in sessions:
                report(ViolationKind.MISSING_SESSION, f"{lesson.id}#{index}: not placed")

    def in_week(week: Week) -> str:
        return f" in week {week}" if len(cycle) > 1 else ""

    for (lesson_id, week, day), labels in days_used.items():
        if len(labels) > 1:
            report(
                ViolationKind.SAME_DAY_REPEAT,
                f"lesson '{lesson_id}' has {len(labels)} sessions on {day}{in_week(week)}: "
                f"{', '.join(labels)}",
            )

    for (kind, res_id, week, day, p), labels in occupancy.items():
        if len(labels) > 1:
            report(
                _CONFLICT_KIND[kind],
                f"{kind} '{res_id}' has {', '.join(labels)} on {day} period {p}{in_week(week)}",
            )

    return violations
