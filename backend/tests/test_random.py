import pytest

from solver.cpsat import solve
from solver.verify import verify
from tests.generators import planted_case

SEEDS = range(20)


@pytest.mark.parametrize("seed", SEEDS)
def test_planted_solution_is_valid(seed: int) -> None:
    case = planted_case(seed)

    assert case.instance.lessons, "generator produced no lesson"
    assert verify(case.instance, case.solution) == []


@pytest.mark.parametrize("seed", SEEDS)
def test_random_instance_is_solved_and_verified(seed: int) -> None:
    case = planted_case(seed)

    result = solve(case.instance, time_limit_s=10, seed=seed)

    assert result.status.has_solution, result.status
    assert verify(case.instance, result.assignments) == []


def test_generator_is_deterministic() -> None:
    assert planted_case(7) == planted_case(7)
