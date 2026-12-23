"""Independent checker for a timetable.

Rechecks every hard rule from the raw instance data. It deliberately shares no code with
the solver side (no OR-Tools, no ``solver.domain``, not even the audience resolution of
``solver.models``): a bug in candidate filtering, in the audience expansion or in the
CP-SAT model cannot hide itself here. ``score`` reuses the expansion written here.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from solver.models import Day, FrozenModel, Instance, Lesson, SessionKind, TimeSlot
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
        if section_id is None or section_id not in sections:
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


def verify(instance: Instance, assignments: Iterable[Assignment]) -> list[Violation]:
    """Return every hard-constraint violation; an empty list means a valid timetable."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    teachers = {t.id: t for t in instance.teachers}
    rooms = {r.id: r for r in instance.rooms}
    reaches = reach(instance)
    kinds = {lesson.id: room_kind(instance, lesson) for lesson in instance.lessons}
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
                occupancy[(level, res_id, a.day, p)].append(label)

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
