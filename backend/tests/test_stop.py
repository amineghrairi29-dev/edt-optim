"""Stopping a solve on request, and solution snapshots in progress events."""

import threading
import time

import pytest

from bench.realistic import Size, generate
from solver.cpsat import solve
from solver.models import Day, Instance
from solver.result import DraftAssignment, Progress, SolveMode, SolveReason, SolveStatus
from solver.search import ProgressReporter
from solver.verify import verify

MODES = [SolveMode.AUTO, SolveMode.DIRECT]


@pytest.fixture(scope="module")
def medium() -> Instance:
    return generate(Size.M, seed=1).instance


@pytest.fixture(scope="module")
def small() -> Instance:
    return generate(Size.S, seed=1).instance


@pytest.mark.parametrize("mode", MODES)
def test_stop_after_first_solution_keeps_it(medium: Instance, mode: SolveMode) -> None:
    stop = threading.Event()

    def on_solution(_: Progress) -> None:
        stop.set()

    started = time.perf_counter()
    result = solve(medium, time_limit_s=60, mode=mode, on_solution=on_solution, stop=stop)

    assert time.perf_counter() - started < 20  # far from the 60 s limit
    assert result.status is SolveStatus.FEASIBLE
    assert result.reason is SolveReason.CANCELLED
    assert verify(medium, result.assignments) == []
    assert not result.fallback_used


def test_stop_without_new_solution_still_stops(medium: Instance) -> None:
    """The stop request is honoured even when no solution comes to trigger the callback."""
    stop = threading.Event()
    threading.Timer(2.0, stop.set).start()

    started = time.perf_counter()
    result = solve(medium, time_limit_s=60, stop=stop)

    assert time.perf_counter() - started < 10
    assert result.reason is SolveReason.CANCELLED
    if result.status.has_solution:
        assert verify(medium, result.assignments) == []


def test_unset_stop_changes_nothing(mini_instance: Instance) -> None:
    result = solve(mini_instance, time_limit_s=10, stop=threading.Event())

    assert (result.status, result.reason) == (SolveStatus.OPTIMAL, None)


class FakeClock:
    """Advances by one second each time it is read: time that depends on no machine."""

    def __init__(self) -> None:
        self.now = -1.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_snapshots_are_throttled_and_complete(small: Instance, mode: SolveMode) -> None:
    """The clock is read once per improving solution: with a 2 s interval, every other
    event carries a snapshot, however fast the machine finds the solutions."""
    events: list[Progress] = []
    sessions = sum(lesson.sessions_per_week for lesson in small.lessons)
    stop = threading.Event()

    def on_solution(progress: Progress) -> None:
        events.append(progress)
        if len(events) == 4:
            stop.set()

    solve(
        small,
        time_limit_s=120,  # not a factor: the search stops after the 4th solution
        num_workers=1,  # same sequence of solutions on every machine
        mode=mode,
        on_solution=on_solution,
        stop=stop,
        solution_interval_s=2.0,
        clock=FakeClock(),
    )

    assert len(events) >= 4
    snapshots = [e for e in events if e.assignments is not None]
    assert snapshots == events[::2]  # the first solution is always sent, then every other
    for event in snapshots:
        assert event.assignments is not None and len(event.assignments) == sessions
        rooms = {a.room_id for a in event.assignments}
        assert (rooms == {None}) is (mode is SolveMode.TWO_PHASE)


def test_reporter_throttles_snapshots() -> None:
    events: list[Progress] = []
    times = iter([0.1, 0.3, 0.55, 0.7, 1.2])
    reporter = ProgressReporter(events.append, snapshot_interval_s=0.5, clock=lambda: next(times))
    reporter.start(SolveMode.DIRECT, offset_s=0.0)
    draft = [
        DraftAssignment(lesson_id="L1", session_index=0, day=Day.MON, start_period=0, room_id=None)
    ]

    for objective in [9, 8, 7, 6, 5]:
        reporter.report(0.0, objective, 0, snapshot=lambda: draft)

    sent = [i for i, e in enumerate(events) if e.assignments is not None]
    assert len(events) == 5
    assert sent == [0, 3, 4]  # at 0.3 and 0.55, less than 0.5 s since the snapshot at 0.1


def test_reporter_reads_the_clock_only_for_snapshots() -> None:
    def clock() -> float:
        raise AssertionError("clock read without a snapshot to throttle")

    events: list[Progress] = []
    reporter = ProgressReporter(events.append, clock=clock)
    reporter.start(SolveMode.DIRECT, offset_s=0.0)

    reporter.report(0.1, 9, 0, snapshot=list)
    reporter.report(0.2, 8, 0)

    assert [e.assignments for e in events] == [None, None]


def test_no_snapshot_unless_requested(mini_instance: Instance) -> None:
    events: list[Progress] = []

    solve(mini_instance, time_limit_s=10, on_solution=events.append)

    assert events and all(e.assignments is None for e in events)
