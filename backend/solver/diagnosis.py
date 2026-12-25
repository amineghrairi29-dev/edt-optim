"""Why no timetable exists, in simple terms (phase D). No LLM: counts and re-solves.

1. ``prechecks``: necessary conditions, by counting. A lesson with nowhere to go, a
   lesson with fewer possible days than weekly sessions (one a day at most), a teacher, a
   class or a kind of room with more periods to hold than open periods. Each
   failed count is a sure cause: no solver can do better.
2. ``blocking_changes``: for a scenario, the changes without which a timetable exists
   again, found by removing them one at a time (then all together), each test being a
   short feasibility solve. The unavailabilities filter the solver's domains instead of
   being constraints, so an assumption core of CP-SAT would need another model; removing
   the changes finds the same kind of core, in the admin's own terms.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import ValidationError

from solver.cpsat import solve
from solver.domain import Need, lesson_candidates, resolve_needs
from solver.models import AudienceRef, Audiences, Instance, TimeSlot, Weights
from solver.result import SolveStatus
from solver.scenario import Change, scenario_instance

MAX_CAUSES = 3


class CauseCode(StrEnum):
    NO_SLOT = "no_slot"  # a lesson: no slot where its teacher, audience and a room all fit
    TOO_FEW_SLOTS = "too_few_slots"  # a lesson: fewer days it can be held than sessions
    TEACHER_OVERLOAD = "teacher_overload"  # more periods to teach than open periods
    AUDIENCE_OVERLOAD = "audience_overload"  # same, for a class (group or subgroup)
    ROOM_KIND_SHORTAGE = "room_kind_shortage"  # more periods of a kind than its rooms hold
    CHANGES = "changes"  # these scenario changes make it impossible (together, if several)


@dataclass(frozen=True)
class Cause:
    code: CauseCode
    entity: str  # lesson, teacher, group, subgroup, room_kind, scenario
    id: str
    needed: float = 0  # periods (or sessions) per week
    available: float = 0
    changes: tuple[int, ...] = ()  # CHANGES: positions in the scenario's list
    together: bool = False  # CHANGES: all must go; else removing any one of them is enough

    @property
    def excess(self) -> float:
        return self.needed - self.available


def _weekly(need: Need) -> float:
    """Periods per week; a fortnightly session counts half (a lower bound on any week)."""
    lesson = need.lesson
    return (lesson.sessions_per_week + lesson.fortnightly_sessions / 2) * lesson.duration


def _open(instance: Instance, off: frozenset[TimeSlot]) -> int:
    grid = instance.grid
    return sum(
        1
        for day in grid.days
        for period in range(len(grid.periods))
        if TimeSlot(day=day, period=period) not in grid.closed | off
    )


def prechecks(instance: Instance) -> list[Cause]:
    """Sure causes, the largest excess first (at most ``MAX_CAUSES``)."""
    needs = resolve_needs(instance)
    causes: list[Cause] = []

    for need in needs.values():
        lesson = need.lesson
        candidates = lesson_candidates(instance, need, with_rooms=False)
        sessions = lesson.sessions_per_week + (1 if lesson.fortnightly_sessions else 0)
        if not candidates:
            causes.append(Cause(CauseCode.NO_SLOT, "lesson", lesson.id, sessions, 0))
        elif lesson.sessions_per_week:
            # At most one session of a lesson a day: the days it can be held.
            fit = len({c.day for c in candidates if c.week is None})
            if fit < lesson.sessions_per_week:
                causes.append(
                    Cause(
                        CauseCode.TOO_FEW_SLOTS, "lesson", lesson.id, lesson.sessions_per_week, fit
                    )
                )

    load: defaultdict[str, float] = defaultdict(float)
    for need in needs.values():
        load[need.lesson.teacher_id] += _weekly(need)
    for teacher in instance.teachers:
        available = _open(instance, teacher.unavailable)
        if load[teacher.id] > available:
            causes.append(
                Cause(
                    CauseCode.TEACHER_OVERLOAD, "teacher", teacher.id, load[teacher.id], available
                )
            )

    audiences = Audiences(instance)
    atom_load: defaultdict[tuple[str, str], float] = defaultdict(float)
    for need in needs.values():
        for atom in need.atoms:
            atom_load[(atom.level, atom.id)] += _weekly(need)
    for atom in audiences.atoms():
        audience = audiences.resolve(AudienceRef(atom.level, atom.id))
        assert audience is not None
        available = _open(instance, audience.unavailable)
        needed = atom_load[(atom.level, atom.id)]
        if needed > available:
            causes.append(
                Cause(CauseCode.AUDIENCE_OVERLOAD, atom.level, atom.id, needed, available)
            )

    kind_load: defaultdict[str, float] = defaultdict(float)
    for need in needs.values():
        kind_load[need.room_kind] += _weekly(need)
    for kind, needed in kind_load.items():
        available = sum(_open(instance, r.unavailable) for r in instance.rooms if r.kind == kind)
        if needed > available:
            causes.append(Cause(CauseCode.ROOM_KIND_SHORTAGE, "room_kind", kind, needed, available))

    causes.sort(key=lambda c: -c.excess)
    return causes[:MAX_CAUSES]


Feasible = Callable[[Instance], bool | None]  # None: not decided within its time


def satisfaction(instance: Instance) -> Instance:
    """The instance without soft criteria: a feasibility question only."""
    zero = Weights(**dict.fromkeys(Weights.model_fields, 0))
    return instance.model_copy(update={"weights": zero})


def solver_feasibility(time_limit_s: float = 10.0) -> Feasible:
    """A short solve: True with a timetable, False if proved impossible, None otherwise."""

    def check(instance: Instance) -> bool | None:
        status = solve(instance, time_limit_s=time_limit_s).status
        if status.has_solution:
            return True
        return False if status is SolveStatus.INFEASIBLE else None

    return check


def blocking_changes(
    base: Mapping[str, Any], changes: Sequence[Change], feasible: Feasible
) -> Cause | None:
    """The changes without which a timetable exists again: each one alone, or else all of
    them together. None if removing them does not help (or cannot be decided)."""
    alone = []
    for index in range(len(changes)):
        kept = [c for i, c in enumerate(changes) if i != index]
        if _feasible(base, kept, feasible):
            alone.append(index)
    if alone:
        return Cause(CauseCode.CHANGES, "scenario", "", changes=tuple(alone))
    if len(changes) > 1 and _feasible(base, [], feasible):
        every = tuple(range(len(changes)))
        return Cause(CauseCode.CHANGES, "scenario", "", changes=every, together=True)
    return None


def _feasible(base: Mapping[str, Any], changes: Sequence[Change], feasible: Feasible) -> bool:
    try:
        instance = scenario_instance(base, changes)
    except ValidationError:
        return False
    return feasible(satisfaction(instance)) is True
