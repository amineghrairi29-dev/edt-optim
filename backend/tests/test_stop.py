"""Stopping a solve on request, and solution snapshots in progress events."""

import threading
import time
from itertools import pairwise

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


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_snapshots_are_throttled_and_complete(medium: Instance, mode: SolveMode) -> None:
    events: list[Progress] = []
    sessions = sum(lesson.sessions_per_week for lesson in medium.lessons)

    solve(
        medium,
        time_limit_s=6,
        mode=mode,
        on_solution=events.append,
        solution_interval_s=0.5,
    )

    snapshots = [e for e in events if e.assignments is not None]
    assert events[0].assignments is not None  # the first solution is always sent
    assert all(b.elapsed_s - a.elapsed_s >= 0.5 for a, b in pairwise(snapshots))
    for event in snapshots:
        assert event.assignments is not None and len(event.assignments) == sessions
        rooms = {a.room_id for a in event.assignments}
        assert (rooms == {None}) is (mode is SolveMode.TWO_PHASE)


def test_reporter_throttles_snapshots() -> None:
    events: list[Progress] = []
    reporter = ProgressReporter(events.append, snapshot_interval_s=0.5)
    reporter.start(SolveMode.DIRECT, offset_s=0.0)
    draft = [
        DraftAssignment(lesson_id="L1", session_index=0, day=Day.MON, start_period=0, room_id=None)
    ]

    for wall, objective in [(0.1, 9), (0.3, 8), (0.55, 7), (0.7, 6), (1.2, 5)]:
        reporter.report(wall, objective, 0, snapshot=lambda: draft)

    sent = [e.elapsed_s for e in events if e.assignments is not None]
    assert len(events) == 5
    assert sent == [0.1, 0.7, 1.2]  # 0.3 and 0.55 are within 0.5 s of the last snapshot


def test_no_snapshot_unless_requested(mini_instance: Instance) -> None:
    events: list[Progress] = []

    solve(mini_instance, time_limit_s=10, on_solution=events.append)

    assert events and all(e.assignments is None for e in events)
