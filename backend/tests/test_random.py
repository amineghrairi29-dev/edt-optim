import pytest

from solver.cpsat import solve
from solver.result import SolveMode, SolveStatus
from solver.score import score
from solver.verify import verify
from tests.generators import planted_case

SEEDS = range(20)


@pytest.mark.parametrize("seed", SEEDS)
def test_planted_solution_is_valid(seed: int) -> None:
    case = planted_case(seed)

    assert case.instance.lessons, "generator produced no lesson"
    assert verify(case.instance, case.solution) == []


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
@pytest.mark.parametrize("seed", SEEDS)
def test_random_instance_is_solved_verified_and_scored(seed: int, mode: SolveMode) -> None:
    case = planted_case(seed)

    result = solve(case.instance, time_limit_s=10, seed=seed, mode=mode)

    assert result.status.has_solution, result.status
    assert result.mode is mode
    assert verify(case.instance, result.assignments) == []
    assert result.score == score(case.instance, result.assignments)
    assert result.objective_value is not None and result.best_bound is not None
    assert result.best_bound <= result.objective_value
    if result.status is SolveStatus.OPTIMAL:
        assert result.objective_value == result.score.total
    else:
        assert result.objective_value >= result.score.total
    # The planted timetable is feasible, so the solver can only do as well or better.
    assert result.objective_value <= score(case.instance, case.solution).total


def test_generator_is_deterministic() -> None:
    assert planted_case(7) == planted_case(7)
