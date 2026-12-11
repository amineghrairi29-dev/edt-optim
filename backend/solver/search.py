"""CP-SAT plumbing shared by the solving phases: running a search, progress, assignments."""

from collections import defaultdict
from collections.abc import Callable, Iterable

from ortools.sat.python import cp_model

from solver.domain import Candidate
from solver.models import Day
from solver.result import Assignment, Progress, SolveStatus

_STATUS = {
    cp_model.OPTIMAL: SolveStatus.OPTIMAL,
    cp_model.FEASIBLE: SolveStatus.FEASIBLE,
    cp_model.INFEASIBLE: SolveStatus.INFEASIBLE,
    cp_model.UNKNOWN: SolveStatus.UNKNOWN,
}

_DAY_ORDER = {day: i for i, day in enumerate(Day)}


class ProgressCallback(cp_model.CpSolverSolutionCallback):
    """Forwards each strictly improving solution to the user callback as a ``Progress``."""

    def __init__(self, on_solution: Callable[[Progress], None], has_objective: bool) -> None:
        super().__init__()
        self._on_solution = on_solution
        self._has_objective = has_objective
        self._best: int | None = None
        self._count = 0
        self.error: BaseException | None = None

    def on_solution_callback(self) -> None:
        objective = round(self.objective_value) if self._has_objective else 0
        if self._best is not None and objective >= self._best:
            return
        self._best = objective
        self._count += 1
        progress = Progress(
            elapsed_s=self.wall_time,
            objective_value=objective,
            best_bound=round(self.best_objective_bound) if self._has_objective else 0,
            solution_count=self._count,
        )
        try:
            self._on_solution(progress)
        except Exception as exc:
            self.error = exc
            self.stop_search()


def run_search(
    model: cp_model.CpModel,
    *,
    time_limit_s: float,
    seed: int,
    num_workers: int,
    callback: ProgressCallback | None = None,
) -> tuple[SolveStatus, cp_model.CpSolver]:
    """Solve ``model``; re-raise an error from the progress callback."""
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = num_workers
    raw_status = solver.solve(model, callback)
    if callback is not None and callback.error is not None:
        raise callback.error
    if raw_status not in _STATUS:
        raise RuntimeError(f"CP-SAT returned {solver.status_name(raw_status)}")
    return _STATUS[raw_status], solver


def to_assignments(placements: Iterable[tuple[Candidate, str]]) -> list[Assignment]:
    """Sessions of each lesson numbered in chronological order; ``placements`` give rooms."""
    by_lesson: defaultdict[str, list[tuple[Candidate, str]]] = defaultdict(list)
    for candidate, room_id in placements:
        by_lesson[candidate.lesson_id].append((candidate, room_id))

    assignments: list[Assignment] = []
    for lesson_id in sorted(by_lesson):
        ordered = sorted(by_lesson[lesson_id], key=lambda p: (_DAY_ORDER[p[0].day], p[0].start))
        assignments.extend(
            Assignment(
                lesson_id=lesson_id,
                session_index=i,
                day=c.day,
                start_period=c.start,
                room_id=room_id,
            )
            for i, (c, room_id) in enumerate(ordered)
        )
    return assignments
