from collections.abc import Callable

import pytest

from solver.cpsat import solve
from solver.models import SessionKind
from solver.result import SolveMode, SolveStatus
from solver.score import score
from solver.verify import verify
from tests.generators import PlantedCase, nested_case, planted_case
from tests.seeds import seeds

SEEDS = range(20)  # instance generation only: quick
SOLVED = seeds(SEEDS, quick=5)  # instances solved by CP-SAT
CASES = [pytest.param(planted_case, id="flat"), pytest.param(nested_case, id="nested")]


@pytest.mark.parametrize("make", CASES)
@pytest.mark.parametrize("seed", SEEDS)
def test_planted_solution_is_valid(seed: int, make: Callable[[int], PlantedCase]) -> None:
    case = make(seed)

    assert case.instance.lessons, "generator produced no lesson"
    assert verify(case.instance, case.solution) == []


@pytest.mark.slow
@pytest.mark.parametrize("make", CASES)
@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
@pytest.mark.parametrize("seed", SOLVED)
def test_random_instance_is_solved_verified_and_scored(
    seed: int, mode: SolveMode, make: Callable[[int], PlantedCase]
) -> None:
    case = make(seed)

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


def test_nested_generator_covers_every_level_and_kind() -> None:
    lessons = [ls for seed in SEEDS for ls in nested_case(seed).instance.lessons]

    assert {ls.audience.level for ls in lessons} == {"section", "group", "subgroup"}
    assert {ls.kind for ls in lessons} == set(SessionKind)
    assert any(ls.room_kind is not None for ls in lessons)
    assert any(nested_case(seed).instance.subgroups for seed in SEEDS)


@pytest.mark.slow
@pytest.mark.parametrize("seed", SOLVED)
def test_room_capacity_is_exact_for_single_period_sessions(seed: int) -> None:
    """Hall's condition per slot is exact when no session spans two periods: phase 2
    always finds rooms for the slots of phase 1, even with nested audiences."""
    case = nested_case(seed, max_duration=1)

    result = solve(case.instance, time_limit_s=10, seed=seed, mode=SolveMode.TWO_PHASE)

    assert result.status.has_solution, result
    assert result.reason is None
    assert verify(case.instance, result.assignments) == []


@pytest.mark.slow
@pytest.mark.parametrize("seed", seeds(range(8), quick=3))
def test_two_phase_and_direct_reach_the_same_optimum(seed: int) -> None:
    case = nested_case(seed)

    two = solve(case.instance, time_limit_s=20, seed=seed, mode=SolveMode.TWO_PHASE)
    direct = solve(case.instance, time_limit_s=20, seed=seed, mode=SolveMode.DIRECT)

    assert two.status is direct.status is SolveStatus.OPTIMAL
    assert two.objective_value == direct.objective_value
