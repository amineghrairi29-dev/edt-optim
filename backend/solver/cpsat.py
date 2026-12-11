"""CP-SAT timetabling model (hard constraints only).

Model
-----
One boolean ``y[c]`` per candidate placement ``c = (lesson, day, start, room)``, created
only for candidates that already satisfy blocks, room compatibility and unavailability
(see ``solver.domain``). There is no session index in the variables: the sessions of a
lesson are interchangeable and at most one per day, so a session is identified by its day.
This removes the symmetry between sessions entirely. Session indices are given afterwards,
in chronological order.

Constraints
-----------
- each lesson:            sum of its y == sessions_per_week
- each lesson and day:    at most one y
- each teacher / group / room and each (day, period): at most one y covering it
"""

from collections import defaultdict

from ortools.sat.python import cp_model

from solver.domain import Candidate, build_domains
from solver.models import Day, Instance
from solver.result import Assignment, ModelStats, SolveResult, SolveStatus

_STATUS = {
    cp_model.OPTIMAL: SolveStatus.OPTIMAL,
    cp_model.FEASIBLE: SolveStatus.FEASIBLE,
    cp_model.INFEASIBLE: SolveStatus.INFEASIBLE,
    cp_model.UNKNOWN: SolveStatus.UNKNOWN,
}

_DAY_ORDER = {day: i for i, day in enumerate(Day)}

type _Resource = tuple[str, str, Day, int]  # (kind, id, day, period)


def solve(
    instance: Instance,
    time_limit_s: float = 60.0,
    seed: int = 0,
    num_workers: int = 8,
) -> SolveResult:
    """Place every session of every lesson without any conflict.

    Results are reproducible for a given ``seed`` only with ``num_workers=1``.
    """
    model = cp_model.CpModel()
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    domains = build_domains(instance)

    choices: list[tuple[Candidate, cp_model.IntVar]] = []
    occupancy: defaultdict[_Resource, list[cp_model.IntVar]] = defaultdict(list)

    for lesson_id, candidates in domains.items():
        lesson = lessons[lesson_id]
        by_day: defaultdict[Day, list[cp_model.IntVar]] = defaultdict(list)
        lesson_vars: list[cp_model.IntVar] = []
        for c in candidates:
            var = model.new_bool_var(f"y[{lesson_id},{c.day},{c.start},{c.room_id}]")
            choices.append((c, var))
            lesson_vars.append(var)
            by_day[c.day].append(var)
            for p in c.periods:
                occupancy[("teacher", lesson.teacher_id, c.day, p)].append(var)
                occupancy[("group", lesson.group_id, c.day, p)].append(var)
                occupancy[("room", c.room_id, c.day, p)].append(var)

        model.add(cp_model.LinearExpr.sum(lesson_vars) == lesson.sessions_per_week)
        for day_vars in by_day.values():
            if len(day_vars) > 1:
                model.add_at_most_one(day_vars)

    for slot_vars in occupancy.values():
        if len(slot_vars) > 1:
            model.add_at_most_one(slot_vars)

    stats = ModelStats(
        num_variables=len(model.proto.variables),
        num_constraints=len(model.proto.constraints),
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = num_workers
    raw_status = solver.solve(model)

    if raw_status not in _STATUS:
        raise RuntimeError(f"CP-SAT returned {solver.status_name(raw_status)}")
    status = _STATUS[raw_status]

    assignments: list[Assignment] = []
    if status.has_solution:
        chosen = [c for c, var in choices if solver.boolean_value(var)]
        assignments = _to_assignments(chosen)

    return SolveResult(
        status=status,
        assignments=tuple(assignments),
        solve_time_s=solver.wall_time,
        stats=stats,
    )


def _to_assignments(chosen: list[Candidate]) -> list[Assignment]:
    by_lesson: defaultdict[str, list[Candidate]] = defaultdict(list)
    for c in chosen:
        by_lesson[c.lesson_id].append(c)

    assignments: list[Assignment] = []
    for lesson_id in sorted(by_lesson):
        ordered = sorted(by_lesson[lesson_id], key=lambda c: (_DAY_ORDER[c.day], c.start))
        assignments.extend(
            Assignment(
                lesson_id=lesson_id,
                session_index=i,
                day=c.day,
                start_period=c.start,
                room_id=c.room_id,
            )
            for i, c in enumerate(ordered)
        )
    return assignments
