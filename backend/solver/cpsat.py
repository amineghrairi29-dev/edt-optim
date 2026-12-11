"""CP-SAT timetabling model.

Model
-----
One boolean ``y[c]`` per candidate placement ``c = (lesson, day, start, room)``, created
only for candidates that already satisfy blocks, room compatibility and unavailability
(see ``solver.domain``). There is no session index in the variables: the sessions of a
lesson are interchangeable and at most one per day, so a session is identified by its day.
This removes the symmetry between sessions entirely. Session indices are given afterwards,
in chronological order.

Hard constraints
----------------
- each lesson:            sum of its y == sessions_per_week
- each lesson and day:    at most one y
- each teacher / group / room and each (day, period): at most one y covering it

Objective
---------
Minimise the weighted soft penalties built by ``solver.soft``.
"""

from collections import defaultdict
from collections.abc import Callable

from ortools.sat.python import cp_model

from solver.domain import build_domains
from solver.models import Day, Instance
from solver.result import ModelStats, Progress, SolveResult
from solver.score import score
from solver.search import ProgressCallback, run_search, to_assignments
from solver.soft import ModelIndex, build_objective


def solve(
    instance: Instance,
    time_limit_s: float = 60.0,
    seed: int = 0,
    num_workers: int = 8,
    on_solution: Callable[[Progress], None] | None = None,
) -> SolveResult:
    """Place every session of every lesson without any conflict, minimising soft penalties.

    Results are reproducible for a given ``seed`` only with ``num_workers=1``.
    ``on_solution`` is called from the solver thread on each improving solution; keep it
    short. An exception it raises stops the search and is re-raised here.
    """
    model = cp_model.CpModel()
    index = _add_hard_constraints(model, instance)
    objective = build_objective(model, instance, index)
    has_objective = bool(objective.variables)
    if has_objective:
        model.minimize(
            cp_model.LinearExpr.weighted_sum(objective.variables, objective.coefficients)
        )

    stats = ModelStats(
        num_variables=len(model.proto.variables),
        num_constraints=len(model.proto.constraints),
    )

    callback = ProgressCallback(on_solution, has_objective) if on_solution else None
    status, solver = run_search(
        model,
        time_limit_s=time_limit_s,
        seed=seed,
        num_workers=num_workers,
        callback=callback,
    )

    if not status.has_solution:
        return SolveResult(status=status, solve_time_s=solver.wall_time, stats=stats)

    chosen = [c for c, var in index.choices if solver.boolean_value(var)]
    assignments = tuple(to_assignments((c, c.room_id) for c in chosen))
    return SolveResult(
        status=status,
        assignments=assignments,
        solve_time_s=solver.wall_time,
        stats=stats,
        objective_value=round(solver.objective_value) if has_objective else 0,
        best_bound=round(solver.best_objective_bound) if has_objective else 0,
        score=score(instance, assignments),
    )


def _add_hard_constraints(model: cp_model.CpModel, instance: Instance) -> ModelIndex:
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    index = ModelIndex()
    occupancy = defaultdict[tuple[str, str, Day, int], list[cp_model.IntVar]](list)
    lesson_day = defaultdict[tuple[str, Day], list[cp_model.IntVar]](list)

    for lesson_id, candidates in build_domains(instance).items():
        lesson = lessons[lesson_id]
        lesson_vars: list[cp_model.IntVar] = []
        for c in candidates:
            var = model.new_bool_var(f"y[{lesson_id},{c.day},{c.start},{c.room_id}]")
            index.choices.append((c, var))
            lesson_vars.append(var)
            lesson_day[(lesson_id, c.day)].append(var)
            for p in c.periods:
                occupancy[("teacher", lesson.teacher_id, c.day, p)].append(var)
                occupancy[("group", lesson.group_id, c.day, p)].append(var)
                occupancy[("room", c.room_id, c.day, p)].append(var)

        model.add(cp_model.LinearExpr.sum(lesson_vars) == lesson.sessions_per_week)

    for day_vars in lesson_day.values():
        if len(day_vars) > 1:
            model.add_at_most_one(day_vars)
    for slot_vars in occupancy.values():
        if len(slot_vars) > 1:
            model.add_at_most_one(slot_vars)

    index.occupancy = dict(occupancy)
    index.lesson_day = dict(lesson_day)
    return index
