"""Quick check of the realistic generator (the benchmark runs with `python -m bench.run`)."""

from bench.realistic import Size, generate
from solver.cpsat import solve
from solver.models import Instance, Week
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


def test_u_instance_has_the_school_shape_and_a_valid_planted_timetable() -> None:
    case = generate(Size.U, seed=1)
    instance = case.instance
    kinds = {room.kind for room in instance.rooms}

    assert verify(instance, case.solution) == []
    assert len(instance.groups) == 85
    assert len(instance.sections) == 23 + 24
    assert instance.subgroups
    assert [sum(r.kind == k for r in instance.rooms) for k in sorted(kinds)] == [10, 8, 1, 21]
    assert {ls.audience.level for ls in instance.lessons} == {"section", "group", "subgroup"}
    assert {ls.kind.value for ls in instance.lessons} == {"C", "TD", "TP", "CI"}
    assert any(ls.duration == 2 for ls in instance.lessons)  # master blocks of 3 hours
    assert generate(Size.U, seed=1) == case


def test_u_q_adds_a_realistic_share_of_fortnightly_sessions_given_in_hours() -> None:
    case = generate(Size.U_Q, seed=1)
    instance = case.instance
    fortnightly = sum(ls.fortnightly_sessions for ls in instance.lessons)

    assert verify(instance, case.solution) == []
    assert instance.cycle == (Week.A, Week.B)
    assert 0.02 <= fortnightly / len(case.solution) <= 0.05  # about 3.5 % in the timetable
    assert any(ls.volume_h is not None and ls.fortnightly_sessions for ls in instance.lessons)
    assert all(ls.volume_h is not None for ls in instance.lessons if ls.duration == 1)
    # The same school otherwise.
    assert len(instance.groups) == len(generate(Size.U, seed=1).instance.groups)
