"""CP-SAT timetabling model.

Model
-----
One boolean ``y[c]`` per candidate placement ``c``, created only for candidates that
already satisfy blocks, room compatibility and unavailability (see ``solver.domain``).
There is no session index in the variables: the sessions of a lesson are interchangeable
and at most one per day, so a session is identified by its day. This removes the symmetry
between sessions entirely. Session indices are given afterwards, in chronological order.

Two ways to use it (``SolveMode``):

- DIRECT: ``c = (lesson, day, start, room)``, slot and room chosen together.
- TWO_PHASE: ``c = (lesson, day, start)``. Rooms are replaced by an exact capacity
  constraint per slot (Hall's condition, see ``solver.rooms``), then a small second model
  assigns the rooms. No soft criterion depends on the room, so nothing is lost in quality.
  Phase 1 relaxes DIRECT: its bound is valid for DIRECT, and an optimum of phase 1 that
  gets rooms is optimal for DIRECT.
- AUTO (default): TWO_PHASE; if no room assignment exists (only possible with
  multi-period sessions), DIRECT with the phase 1 slots as hints, in the time left.

Hard constraints
----------------
- each lesson:            sum of its y == sessions_per_week
- each lesson and day:    at most one y
- each teacher and each (day, period): at most one y covering it
- each atom (subgroup, or group without subgroups) and each (day, period): at most one
  y covering it. A session covers every atom of its audience (a section's lecture covers
  all its subgroups), so two sessions whose audiences share an atom never overlap.
- rooms, DIRECT:          each room and each (day, period): at most one y covering it
- rooms, TWO_PHASE:       room capacity per (room kind, day, period, audience size
  threshold)

Objective
---------
Minimise the weighted soft penalties built by ``solver.soft``.
"""

import threading
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from solver.domain import Candidate, Need, build_domains, resolve_needs
from solver.models import Day, Instance
from solver.result import (
    ModelStats,
    Progress,
    SolveMode,
    SolveReason,
    SolveResult,
    SolveStatus,
)
from solver.rooms import add_room_capacity, assign_rooms
from solver.score import score
from solver.search import ProgressCallback, ProgressReporter, run_search, to_assignments
from solver.soft import ModelIndex, build_objective

MAX_RESERVE_S = 10.0  # time kept after phase 1 for the rooms and a possible fallback
RESERVE_FRACTION = 0.1
_MIN_PHASE_S = 0.1


def solve(
    instance: Instance,
    time_limit_s: float = 60.0,
    seed: int = 0,
    num_workers: int = 8,
    on_solution: Callable[[Progress], None] | None = None,
    mode: SolveMode = SolveMode.AUTO,
    stop: threading.Event | None = None,
    solution_interval_s: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> SolveResult:
    """Place every session of every lesson without any conflict, minimising soft penalties.

    Results are reproducible for a given ``seed`` only with ``num_workers=1``.
    ``on_solution`` is called from the solver thread on each improving solution; keep it
    short. An exception it raises stops the search and is re-raised here.

    In TWO_PHASE and AUTO, phase 1 gets ``time_limit_s`` minus a reserve of
    min(10 s, 10 %); the rooms and a possible fallback use the reserve and any time
    phase 1 leaves unused.

    Setting ``stop`` (from any thread) stops the search: the best solution found so far
    is kept, the rooms are still assigned in two-phase mode, there is no fallback, and
    ``reason`` is CANCELLED. With ``solution_interval_s``, progress events carry the
    current solution's assignments, at most once per interval of ``clock`` (real time;
    tests inject a fake clock).
    """
    reporter = ProgressReporter(on_solution, solution_interval_s, clock) if on_solution else None
    run = _Run(instance, resolve_needs(instance), seed, num_workers, reporter, stop)
    if mode is SolveMode.DIRECT:
        return _solve_direct(run, time_limit_s)
    return _solve_two_phase(run, time_limit_s, fallback=mode is SolveMode.AUTO)


@dataclass(frozen=True)
class _Run:
    instance: Instance
    needs: dict[str, Need]
    seed: int
    num_workers: int
    reporter: ProgressReporter | None
    stop: threading.Event | None

    @property
    def stopped(self) -> bool:
        return self.stop is not None and self.stop.is_set()


@dataclass
class _Model:
    model: cp_model.CpModel
    index: ModelIndex
    has_objective: bool
    stats: ModelStats


@dataclass
class _Search:
    status: SolveStatus
    wall_time_s: float
    objective: int = 0
    bound: int = 0
    chosen: list[Candidate] = field(default_factory=list)


def _build(instance: Instance, needs: dict[str, Need], *, with_rooms: bool) -> _Model:
    model = cp_model.CpModel()
    index = _add_hard_constraints(model, instance, needs, with_rooms=with_rooms)
    if not with_rooms:
        add_room_capacity(model, instance, needs, index.choices)
    objective = build_objective(model, instance, index)
    if objective.variables:
        model.minimize(
            cp_model.LinearExpr.weighted_sum(objective.variables, objective.coefficients)
        )
    stats = ModelStats(
        num_variables=len(model.proto.variables),
        num_constraints=len(model.proto.constraints),
    )
    return _Model(model, index, bool(objective.variables), stats)


def _search(
    built: _Model,
    run: _Run,
    *,
    time_limit_s: float,
    mode: SolveMode,
    offset_s: float,
) -> _Search:
    callback = None
    if run.reporter is not None:
        run.reporter.start(mode, offset_s)
        callback = ProgressCallback(run.reporter, built.has_objective, built.index.choices)
    status, solver = run_search(
        built.model,
        time_limit_s=max(time_limit_s, _MIN_PHASE_S),
        seed=run.seed,
        num_workers=run.num_workers,
        callback=callback,
        stop=run.stop,
    )
    if not status.has_solution:
        return _Search(status, solver.wall_time)
    return _Search(
        status,
        solver.wall_time,
        objective=round(solver.objective_value) if built.has_objective else 0,
        bound=round(solver.best_objective_bound) if built.has_objective else 0,
        chosen=[c for c, var in built.index.choices if solver.boolean_value(var)],
    )


def _solve_direct(run: _Run, time_limit_s: float) -> SolveResult:
    built = _build(run.instance, run.needs, with_rooms=True)
    found = _search(built, run, time_limit_s=time_limit_s, mode=SolveMode.DIRECT, offset_s=0.0)
    return _result(
        run,
        found,
        placements=[(c, _room(c)) for c in found.chosen],
        solve_time_s=found.wall_time_s,
        stats=built.stats,
        mode=SolveMode.DIRECT,
    )


def _solve_two_phase(run: _Run, time_limit_s: float, *, fallback: bool) -> SolveResult:
    instance = run.instance
    reserve = min(MAX_RESERVE_S, RESERVE_FRACTION * time_limit_s)
    slots_model = _build(instance, run.needs, with_rooms=False)
    slots = _search(
        slots_model,
        run,
        time_limit_s=time_limit_s - reserve,
        mode=SolveMode.TWO_PHASE,
        offset_s=0.0,
    )
    elapsed = slots.wall_time_s
    if not slots.status.has_solution:
        return _result(
            run,
            slots,
            placements=[],
            solve_time_s=elapsed,
            stats=slots_model.stats,
            mode=SolveMode.TWO_PHASE,
        )

    # Not stoppable: assigning rooms is quick, and keeps the best solution usable.
    rooms = assign_rooms(
        instance,
        run.needs,
        slots.chosen,
        time_limit_s=max(time_limit_s - elapsed, _MIN_PHASE_S),
        seed=run.seed,
        num_workers=run.num_workers,
    )
    elapsed += rooms.wall_time_s
    if rooms.rooms is not None:
        return _result(
            run,
            slots,
            placements=list(zip(slots.chosen, rooms.rooms, strict=True)),
            solve_time_s=elapsed,
            stats=slots_model.stats,
            mode=SolveMode.TWO_PHASE,
        )
    if not fallback or run.stopped:
        return _result(
            run,
            _Search(SolveStatus.UNKNOWN, elapsed),
            placements=[],
            solve_time_s=elapsed,
            stats=slots_model.stats,
            mode=SolveMode.TWO_PHASE,
            reason=SolveReason.ROOM_PHASE_FAILED,
        )

    direct_model = _build(instance, run.needs, with_rooms=True)
    chosen_slots = {(c.lesson_id, c.day, c.start) for c in slots.chosen}
    for c, var in direct_model.index.choices:
        if (c.lesson_id, c.day, c.start) not in chosen_slots:
            direct_model.model.add_hint(var, False)
    direct = _search(
        direct_model,
        run,
        time_limit_s=time_limit_s - elapsed,
        mode=SolveMode.DIRECT,
        offset_s=elapsed,
    )
    elapsed += direct.wall_time_s
    if direct.status is SolveStatus.FEASIBLE:
        # Phase 1 relaxes DIRECT: its bound holds for DIRECT too.
        direct.bound = max(direct.bound, slots.bound)
        if direct.objective == direct.bound:
            direct.status = SolveStatus.OPTIMAL
    return _result(
        run,
        direct,
        placements=[(c, _room(c)) for c in direct.chosen],
        solve_time_s=elapsed,
        stats=direct_model.stats,
        mode=SolveMode.DIRECT,
        fallback_used=True,
        reason=SolveReason.ROOM_PHASE_FAILED if direct.status is SolveStatus.UNKNOWN else None,
    )


def _result(
    run: _Run,
    found: _Search,
    *,
    placements: list[tuple[Candidate, str]],
    solve_time_s: float,
    stats: ModelStats,
    mode: SolveMode,
    fallback_used: bool = False,
    reason: SolveReason | None = None,
) -> SolveResult:
    if run.stopped:
        reason = SolveReason.CANCELLED
    if not found.status.has_solution:
        if reason is None and found.status is SolveStatus.UNKNOWN:
            reason = SolveReason.TIME_LIMIT
        return SolveResult(
            status=found.status,
            mode=mode,
            fallback_used=fallback_used,
            reason=reason,
            solve_time_s=solve_time_s,
            stats=stats,
        )
    assignments = tuple(to_assignments(placements))
    return SolveResult(
        status=found.status,
        mode=mode,
        fallback_used=fallback_used,
        assignments=assignments,
        solve_time_s=solve_time_s,
        stats=stats,
        objective_value=found.objective,
        best_bound=found.bound,
        reason=reason,
        score=score(run.instance, assignments),
    )


def _room(candidate: Candidate) -> str:
    assert candidate.room_id is not None, "direct candidates always carry a room"
    return candidate.room_id


def _add_hard_constraints(
    model: cp_model.CpModel, instance: Instance, needs: dict[str, Need], *, with_rooms: bool
) -> ModelIndex:
    index = ModelIndex()
    occupancy = defaultdict[tuple[str, str, Day, int], list[cp_model.IntVar]](list)
    lesson_day = defaultdict[tuple[str, Day], list[cp_model.IntVar]](list)

    for lesson_id, candidates in build_domains(instance, needs, with_rooms=with_rooms).items():
        need = needs[lesson_id]
        lesson = need.lesson
        lesson_vars: list[cp_model.IntVar] = []
        for c in candidates:
            name = f"{lesson_id},{c.day},{c.start}" + (f",{c.room_id}" if c.room_id else "")
            var = model.new_bool_var(f"y[{name}]")
            index.choices.append((c, var))
            lesson_vars.append(var)
            lesson_day[(lesson_id, c.day)].append(var)
            for p in c.periods:
                occupancy[("teacher", lesson.teacher_id, c.day, p)].append(var)
                for atom in need.atoms:  # ("group" | "subgroup", id)
                    occupancy[(atom.level, atom.id, c.day, p)].append(var)
                if c.room_id is not None:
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
