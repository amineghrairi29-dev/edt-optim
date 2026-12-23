"""CP-SAT plumbing shared by the solving phases: running a search, progress, assignments."""

import threading
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator

from ortools.sat.python import cp_model

from solver.domain import Candidate
from solver.models import Day
from solver.result import Assignment, DraftAssignment, Progress, SolveMode, SolveStatus

_STATUS = {
    cp_model.OPTIMAL: SolveStatus.OPTIMAL,
    cp_model.FEASIBLE: SolveStatus.FEASIBLE,
    cp_model.INFEASIBLE: SolveStatus.INFEASIBLE,
    cp_model.UNKNOWN: SolveStatus.UNKNOWN,
}

_DAY_ORDER = {day: i for i, day in enumerate(Day)}
_STOP_POLL_S = 0.05


class ProgressReporter:
    """Turns improving solutions of successive phases into ``Progress`` events.

    ``elapsed_s`` runs across phases (``offset_s`` = search time of earlier phases). Only
    strictly improving objectives are forwarded, compared within the current mode. With
    ``snapshot_interval_s``, an event carries the current solution's assignments when at
    least that long has passed on ``clock`` since the last snapshot (the first one always
    does). ``clock`` is real time by default: it also counts the time between phases,
    which the solver's own clock leaves out. Tests inject a fake one.
    """

    def __init__(
        self,
        on_solution: Callable[[Progress], None],
        snapshot_interval_s: float | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._on_solution = on_solution
        self._interval = snapshot_interval_s
        self._clock = clock
        self._last_snapshot: float | None = None
        self._mode: SolveMode | None = None
        self._offset_s = 0.0
        self._best: int | None = None
        self._count = 0

    def start(self, mode: SolveMode, offset_s: float) -> None:
        if mode is not self._mode:
            self._mode, self._best = mode, None
        self._offset_s = offset_s

    def report(
        self,
        wall_time_s: float,
        objective: int,
        bound: int,
        snapshot: Callable[[], list[DraftAssignment]] | None = None,
    ) -> None:
        assert self._mode is not None, "start() a phase first"
        if self._best is not None and objective >= self._best:
            return
        self._best = objective
        self._count += 1
        elapsed = self._offset_s + wall_time_s
        assignments = None
        if snapshot is not None and self._interval is not None:
            now = self._clock()
            if self._last_snapshot is None or now - self._last_snapshot >= self._interval:
                assignments = tuple(snapshot())
                self._last_snapshot = now
        self._on_solution(
            Progress(
                mode=self._mode,
                elapsed_s=elapsed,
                objective_value=objective,
                best_bound=bound,
                solution_count=self._count,
                assignments=assignments,
            )
        )


class ProgressCallback(cp_model.CpSolverSolutionCallback):
    """Passes each solution to the reporter; an error it raises stops the search."""

    def __init__(
        self,
        reporter: ProgressReporter,
        has_objective: bool,
        choices: list[tuple[Candidate, cp_model.IntVar]],
    ) -> None:
        super().__init__()
        self._reporter = reporter
        self._has_objective = has_objective
        self._choices = choices
        self.error: BaseException | None = None

    def _snapshot(self) -> list[DraftAssignment]:
        chosen = [c for c, var in self._choices if self.boolean_value(var)]
        return to_drafts(chosen)

    def on_solution_callback(self) -> None:
        objective = round(self.objective_value) if self._has_objective else 0
        bound = round(self.best_objective_bound) if self._has_objective else 0
        try:
            self._reporter.report(self.wall_time, objective, bound, self._snapshot)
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
    stop: threading.Event | None = None,
) -> tuple[SolveStatus, cp_model.CpSolver]:
    """Solve ``model``; re-raise an error from the progress callback.

    Setting ``stop`` stops the search within ~50 ms, even when no new solution comes;
    the best solution found so far is kept (status FEASIBLE, or UNKNOWN if none).
    """
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.random_seed = seed
    solver.parameters.num_workers = num_workers

    done = threading.Event()
    watcher = None
    if stop is not None:
        watcher = threading.Thread(target=_watch, args=(stop, done, solver), daemon=True)
        watcher.start()
    try:
        raw_status = solver.solve(model, callback)
    finally:
        done.set()
        if watcher is not None:
            watcher.join()

    if callback is not None and callback.error is not None:
        raise callback.error
    if raw_status not in _STATUS:
        raise RuntimeError(f"CP-SAT returned {solver.status_name(raw_status)}")
    return _STATUS[raw_status], solver


def add_at_most_one_each(model: cp_model.CpModel, groups: Iterable[list[cp_model.IntVar]]) -> None:
    """At most one variable of each group. Identical groups are added once: weekly
    sessions put the same variables in the groups of both weeks."""
    seen: set[tuple[int, ...]] = set()
    for group in groups:
        if len(group) < 2:
            continue
        key = tuple(sorted(v.index for v in group))
        if key not in seen:
            seen.add(key)
            model.add_at_most_one(group)


def _watch(stop: threading.Event, done: threading.Event, solver: cp_model.CpSolver) -> None:
    while not done.is_set():
        if stop.wait(_STOP_POLL_S):
            # Keep asking until the search is over: a request made while the solver is
            # still starting could otherwise be missed.
            while not done.wait(_STOP_POLL_S):
                solver.stop_search()
            return


def _numbered[R](placements: Iterable[tuple[Candidate, R]]) -> Iterator[tuple[int, Candidate, R]]:
    """Each placement with its session index within its lesson: weekly sessions first, in
    chronological order, then fortnightly ones by week, day and start."""
    by_lesson: defaultdict[str, list[tuple[Candidate, R]]] = defaultdict(list)
    for candidate, room in placements:
        by_lesson[candidate.lesson_id].append((candidate, room))
    for lesson_id in sorted(by_lesson):
        ordered = sorted(
            by_lesson[lesson_id],
            key=lambda p: (
                p[0].week is not None,
                p[0].week or "",
                _DAY_ORDER[p[0].day],
                p[0].start,
            ),
        )
        for i, (candidate, room) in enumerate(ordered):
            yield i, candidate, room


def to_assignments(placements: Iterable[tuple[Candidate, str]]) -> list[Assignment]:
    """Sessions of each lesson numbered in chronological order; ``placements`` give rooms."""
    return [
        Assignment(
            lesson_id=c.lesson_id,
            session_index=i,
            day=c.day,
            start_period=c.start,
            room_id=room_id,
            week=c.week,
        )
        for i, c, room_id in _numbered(placements)
    ]


def to_drafts(chosen: Iterable[Candidate]) -> list[DraftAssignment]:
    """Intermediate solution; rooms only in the direct model."""
    return [
        DraftAssignment(
            lesson_id=c.lesson_id,
            session_index=i,
            day=c.day,
            start_period=c.start,
            room_id=room_id,
            week=c.week,
        )
        for i, c, room_id in _numbered((c, c.room_id) for c in chosen)
    ]
