"""Soft criteria as CP-SAT objective terms.

Every penalty variable only gets lower bounds (``pen >= ...``). Since the objective
minimises a positive combination of them, at an optimum each one takes its true value;
in any other solution the objective can only overestimate the real penalty. Hence
``objective == score().total`` at OPTIMAL and ``objective >= score().total`` otherwise.

``o[r, w, d, p]`` (occupancy of resource r in week w, on day d, period p) is the sum of the
placement variables covering that slot. Hard constraints keep it 0/1, so it needs no
variable.

Weeks: every criterion is counted in each week of the cycle and summed (week A + week B
once there are fortnightly sessions). Where both weeks are the same for a resource and a
day (no fortnightly session can land there), the terms are built once and weighted twice.

A criterion whose weight is 0 is not built at all: no variable, no constraint.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from ortools.sat.python import cp_model

from solver.domain import Candidate
from solver.models import Audiences, Day, Instance, TimeSlot, Week

# (kind, resource id, week, day, period); kind is "teacher", "room", or the level of an
# atom: "group" (a group without subgroups) or "subgroup".
type OccupancyKey = tuple[str, str, Week, Day, int]

_WEEK = list(Day)


@dataclass
class ModelIndex:
    """Placement variables built by the hard model, indexed for the soft criteria."""

    cycle: tuple[Week, ...] = (Week.A,)
    choices: list[tuple[Candidate, cp_model.IntVar]] = field(default_factory=list)
    occupancy: dict[OccupancyKey, list[cp_model.IntVar]] = field(default_factory=dict)
    lesson_day: dict[tuple[str, Week, Day], list[cp_model.IntVar]] = field(default_factory=dict)


def weekly_terms[K](
    table: Mapping[K, list[cp_model.IntVar]], keys: Mapping[Week, Sequence[K]]
) -> list[tuple[Week, int]]:
    """Weeks to build a term for, each with the number of weeks it stands for.

    ``keys[week]`` lists the ``table`` keys the term reads in that week of the cycle. When
    every week reads the same variables, one term for the first week stands for all."""
    cycle = list(keys)

    def variables(week: Week) -> tuple[tuple[int, ...], ...]:
        return tuple(tuple(v.index for v in table.get(k, [])) for k in keys[week])

    if len(cycle) == 1 or len({variables(w) for w in cycle}) == 1:
        return [(cycle[0], len(cycle))]
    return [(w, 1) for w in cycle]


@dataclass
class Objective:
    variables: list[cp_model.IntVar] = field(default_factory=list)
    coefficients: list[int] = field(default_factory=list)

    def add(self, var: cp_model.IntVar, coefficient: int) -> None:
        self.variables.append(var)
        self.coefficients.append(coefficient)


def build_objective(model: cp_model.CpModel, instance: Instance, index: ModelIndex) -> Objective:
    w = instance.weights
    objective = Objective()
    if w.group_gap:
        # Per atom: the gaps one student lives (lectures, tutorials, practicals together).
        for atom in Audiences(instance).atoms():
            _add_gaps(model, instance, index, objective, atom.level, atom.id, w.group_gap)
    if w.teacher_gap:
        for teacher in instance.teachers:
            _add_gaps(model, instance, index, objective, "teacher", teacher.id, w.teacher_gap)
    if w.teacher_day:
        _add_teacher_days(model, instance, index, objective, w.teacher_day)
    if w.teacher_avoid:
        _add_avoid(instance, index, objective, w.teacher_avoid)
    if w.lesson_spread:
        _add_spread(model, instance, index, objective, w.lesson_spread)
    if w.late_slot or w.saturday:
        _add_late_and_saturday(instance, index, objective, w.late_slot, w.saturday)
    return objective


def _occ(index: ModelIndex, key: OccupancyKey) -> cp_model.LinearExpr:
    return cp_model.LinearExpr.sum(index.occupancy.get(key, []))


def _add_gaps(
    model: cp_model.CpModel,
    instance: Instance,
    index: ModelIndex,
    objective: Objective,
    kind: str,
    res_id: str,
    weight: int,
) -> None:
    """gap[p] >= before[p-1] + after[p+1] - 1 - o[p], over the whole day, in each week.

    before[p]: occupied at p or earlier; after[p]: occupied at p or later.
    Only periods strictly between the first and last possibly occupied ones can be gaps.
    """
    n = len(instance.grid.periods)
    for day in instance.grid.days:
        terms = weekly_terms(
            index.occupancy,
            {w: [(kind, res_id, w, day, p) for p in range(n)] for w in index.cycle},
        )
        for week, times in terms:
            keys = [(kind, res_id, week, day, p) for p in range(n)]
            possible = [p for p in range(n) if index.occupancy.get(keys[p])]
            if not possible or possible[-1] - possible[0] < 2:
                continue
            first, last = possible[0], possible[-1]
            name = f"{kind}[{res_id},{week if len(terms) > 1 else ''},{day}]"

            before: dict[int, cp_model.IntVar] = {}
            for p in range(first, last - 1):
                b = model.new_bool_var(f"before_{name}_{p}")
                model.add(b >= _occ(index, keys[p]))
                if p - 1 in before:
                    model.add(b >= before[p - 1])
                before[p] = b

            after: dict[int, cp_model.IntVar] = {}
            for p in range(last, first + 1, -1):
                a = model.new_bool_var(f"after_{name}_{p}")
                model.add(a >= _occ(index, keys[p]))
                if p + 1 in after:
                    model.add(a >= after[p + 1])
                after[p] = a

            for p in range(first + 1, last):
                gap = model.new_bool_var(f"gap_{name}_{p}")
                model.add(gap >= before[p - 1] + after[p + 1] - 1 - _occ(index, keys[p]))
                objective.add(gap, weight * times)


def _add_teacher_days(
    model: cp_model.CpModel,
    instance: Instance,
    index: ModelIndex,
    objective: Objective,
    weight: int,
) -> None:
    """present[t, w, d] >= o[t, w, d, p] for every period p."""
    n = len(instance.grid.periods)
    for teacher in instance.teachers:
        for day in instance.grid.days:
            terms = weekly_terms(
                index.occupancy,
                {w: [("teacher", teacher.id, w, day, p) for p in range(n)] for w in index.cycle},
            )
            for week, times in terms:
                keys = [("teacher", teacher.id, week, day, p) for p in range(n)]
                keys = [k for k in keys if index.occupancy.get(k)]
                if not keys:
                    continue
                suffix = f",{week}" if len(terms) > 1 else ""
                present = model.new_bool_var(f"present[{teacher.id},{day}{suffix}]")
                for key in keys:
                    model.add(present >= _occ(index, key))
                objective.add(present, weight * times)


def _add_avoid(instance: Instance, index: ModelIndex, objective: Objective, weight: int) -> None:
    """No new variable: each placement costs weight x (number of its periods avoided) x
    (number of weeks of the cycle it is held in)."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    avoid = {t.id: t.avoid for t in instance.teachers}
    for candidate, var in index.choices:
        slots = avoid[lessons[candidate.lesson_id].teacher_id]
        hits = sum(TimeSlot(day=candidate.day, period=p) in slots for p in candidate.periods)
        if hits:
            objective.add(var, weight * hits * len(candidate.weeks(index.cycle)))


def _add_late_and_saturday(
    instance: Instance, index: ModelIndex, objective: Objective, late: int, saturday: int
) -> None:
    """No new variable: a placement costs ``late`` if it covers the last period of the
    day, plus ``saturday`` per period on Saturday, times the weeks it is held in."""
    last = len(instance.grid.periods) - 1
    for candidate, var in index.choices:
        cost = late * (last in candidate.periods)
        if candidate.day is Day.SAT:
            cost += saturday * len(candidate.periods)
        if cost:
            objective.add(var, cost * len(candidate.weeks(index.cycle)))


def _add_spread(
    model: cp_model.CpModel,
    instance: Instance,
    index: ModelIndex,
    objective: Objective,
    weight: int,
) -> None:
    """spread[l, w, d] >= u[l, w, d] + u[l, w, d+1] - 1 for consecutive days of the week."""
    for lesson in instance.lessons:
        if lesson.session_count < 2:
            continue
        for first, second in pairwise(_WEEK):
            terms = weekly_terms(
                index.lesson_day,
                {w: [(lesson.id, w, first), (lesson.id, w, second)] for w in index.cycle},
            )
            for week, times in terms:
                first_vars: Sequence[cp_model.IntVar] = index.lesson_day.get(
                    (lesson.id, week, first), []
                )
                second_vars: Sequence[cp_model.IntVar] = index.lesson_day.get(
                    (lesson.id, week, second), []
                )
                if not first_vars or not second_vars:
                    continue
                suffix = f",{week}" if len(terms) > 1 else ""
                spread = model.new_bool_var(f"spread[{lesson.id},{first}{suffix}]")
                model.add(
                    spread
                    >= cp_model.LinearExpr.sum(first_vars)
                    + cp_model.LinearExpr.sum(second_vars)
                    - 1
                )
                objective.add(spread, weight * times)
