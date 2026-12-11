from itertools import pairwise

import pytest

from solver.cpsat import solve
from solver.models import Instance
from solver.result import Progress, SolveMode, SolveStatus
from tests.builders import NO_SOFT
from tests.generators import planted_case


def test_progress_reports_improving_solutions() -> None:
    # Seed 1 is known to go through many improving solutions before the optimum.
    instance = planted_case(1).instance
    events: list[Progress] = []

    result = solve(instance, time_limit_s=10, num_workers=1, on_solution=events.append)

    assert len(events) >= 3
    assert all(e.mode is result.mode is SolveMode.TWO_PHASE for e in events)
    assert [e.solution_count for e in events] == list(range(1, len(events) + 1))
    assert all(b.objective_value < a.objective_value for a, b in pairwise(events))
    assert all(b.best_bound >= a.best_bound for a, b in pairwise(events))
    assert all(b.elapsed_s >= a.elapsed_s for a, b in pairwise(events))
    assert all(e.best_bound <= e.objective_value for e in events)
    assert events[-1].objective_value == result.objective_value


def test_progress_without_objective_reports_one_solution(mini_instance: Instance) -> None:
    events: list[Progress] = []

    solve(
        mini_instance.model_copy(update={"weights": NO_SOFT}),
        time_limit_s=10,
        on_solution=events.append,
    )

    assert [(e.objective_value, e.best_bound) for e in events] == [(0, 0)]


def test_callback_error_stops_search_and_is_raised(mini_instance: Instance) -> None:
    def boom(_: Progress) -> None:
        raise ValueError("stop here")

    with pytest.raises(ValueError, match="stop here"):
        solve(mini_instance, time_limit_s=10, on_solution=boom)


def test_progress_is_optional(mini_instance: Instance) -> None:
    assert solve(mini_instance, time_limit_s=10).status is SolveStatus.OPTIMAL
