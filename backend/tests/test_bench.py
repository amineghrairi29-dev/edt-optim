"""Quick check of the realistic generator (the benchmark runs with `python -m bench.run`)."""

from bench.realistic import Size, generate
from solver.cpsat import solve
from solver.models import Instance
from solver.verify import verify


def test_small_realistic_instance_is_feasible_and_verified() -> None:
    case = generate(Size.S, seed=0)

    assert verify(case.instance, case.solution) == []

    # A solution comes in well under a second; proving optimality takes longer.
    result = solve(case.instance, time_limit_s=5, seed=0)

    assert result.status.has_solution, result.status
    assert verify(case.instance, result.assignments) == []


def test_generator_is_seeded_and_round_trips_json() -> None:
    first = generate(Size.S, seed=3)

    assert generate(Size.S, seed=3) == first
    assert Instance.model_validate_json(first.instance.model_dump_json()) == first.instance
