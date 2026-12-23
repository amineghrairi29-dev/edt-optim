"""Soft criteria as CP-SAT objective terms.

Every penalty variable only gets lower bounds (``pen >= ...``). Since the objective
minimises a positive combination of them, at an optimum each one takes its true value;
in any other solution the objective can only overestimate the real penalty. Hence
``objective == score().total`` at OPTIMAL and ``objective >= score().total`` otherwise.

``o[r, d, p]`` (occupancy of resource r on day d, period p) is the sum of the placement
variables covering that slot. Hard constraints keep it 0/1, so it needs no variable.

A criterion whose weight is 0 is not built at all: no variable, no constraint.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from ortools.sat.python import cp_model

from solver.domain import Candidate
from solver.models import Audiences, Day, Instance, TimeSlot

# (kind, resource id, day, period); kind is "teacher", "room", or the level of an atom:
# "group" (a group without subgroups) or "subgroup".
type OccupancyKey = tuple[str, str, Day, int]

_WEEK = list(Day)


@dataclass
class ModelIndex:
    """Placement variables built by the hard model, indexed for the soft criteria."""

    choices: list[tuple[Candidate, cp_model.IntVar]] = field(default_factory=list)
    occupancy: dict[OccupancyKey, list[cp_model.IntVar]] = field(default_factory=dict)
    lesson_day: dict[tuple[str, Day], list[cp_model.IntVar]] = field(default_factory=dict)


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
    """gap[p] >= before[p-1] + after[p+1] - 1 - o[p], over the whole day.

    before[p]: occupied at p or earlier; after[p]: occupied at p or later.
    Only periods strictly between the first and last possibly occupied ones can be gaps.
    """
    n = len(instance.grid.periods)
    for day in instance.grid.days:
        possible = [p for p in range(n) if index.occupancy.get((kind, res_id, day, p))]
        if not possible or possible[-1] - possible[0] < 2:
            continue
        first, last = possible[0], possible[-1]
        name = f"{kind}[{res_id},{day}]"

        before: dict[int, cp_model.IntVar] = {}
        for p in range(first, last - 1):
            b = model.new_bool_var(f"before_{name}_{p}")
            model.add(b >= _occ(index, (kind, res_id, day, p)))
            if p - 1 in before:
                model.add(b >= before[p - 1])
            before[p] = b

        after: dict[int, cp_model.IntVar] = {}
        for p in range(last, first + 1, -1):
            a = model.new_bool_var(f"after_{name}_{p}")
            model.add(a >= _occ(index, (kind, res_id, day, p)))
            if p + 1 in after:
                model.add(a >= after[p + 1])
            after[p] = a

        for p in range(first + 1, last):
            gap = model.new_bool_var(f"gap_{name}_{p}")
            model.add(gap >= before[p - 1] + after[p + 1] - 1 - _occ(index, (kind, res_id, day, p)))
            objective.add(gap, weight)


def _add_teacher_days(
    model: cp_model.CpModel,
    instance: Instance,
    index: ModelIndex,
    objective: Objective,
    weight: int,
) -> None:
    """present[t, d] >= o[t, d, p] for every period p."""
    n = len(instance.grid.periods)
    for teacher in instance.teachers:
        for day in instance.grid.days:
            keys = [("teacher", teacher.id, day, p) for p in range(n)]
            keys = [k for k in keys if index.occupancy.get(k)]
            if not keys:
                continue
            present = model.new_bool_var(f"present[{teacher.id},{day}]")
            for key in keys:
                model.add(present >= _occ(index, key))
            objective.add(present, weight)


def _add_avoid(instance: Instance, index: ModelIndex, objective: Objective, weight: int) -> None:
    """No new variable: each placement costs weight x (number of its periods avoided)."""
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    avoid = {t.id: t.avoid for t in instance.teachers}
    for candidate, var in index.choices:
        slots = avoid[lessons[candidate.lesson_id].teacher_id]
        hits = sum(TimeSlot(day=candidate.day, period=p) in slots for p in candidate.periods)
        if hits:
            objective.add(var, weight * hits)


def _add_spread(
    model: cp_model.CpModel,
    instance: Instance,
    index: ModelIndex,
    objective: Objective,
    weight: int,
) -> None:
    """spread[l, d] >= u[l, d] + u[l, d+1] - 1 for consecutive days of the week."""
    for lesson in instance.lessons:
        if lesson.sessions_per_week < 2:
            continue
        for first, second in pairwise(_WEEK):
            first_vars: Sequence[cp_model.IntVar] = index.lesson_day.get((lesson.id, first), [])
            second_vars: Sequence[cp_model.IntVar] = index.lesson_day.get((lesson.id, second), [])
            if not first_vars or not second_vars:
                continue
            spread = model.new_bool_var(f"spread[{lesson.id},{first}]")
            model.add(
                spread
                >= cp_model.LinearExpr.sum(first_vars) + cp_model.LinearExpr.sum(second_vars) - 1
            )
            objective.add(spread, weight)
