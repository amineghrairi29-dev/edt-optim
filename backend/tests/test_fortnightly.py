"""Fortnightly sessions ("Q"): a two-week cycle, weeks A and B chosen by the solver."""

import itertools
import random
from typing import Any

import pytest
from pydantic import ValidationError

from solver.cpsat import solve
from solver.models import Day, Instance, Lesson, Week
from solver.result import Assignment, Criterion, SolveMode, SolveStatus
from solver.score import score
from solver.verify import ViolationKind, verify
from tests.builders import NO_SOFT, only
from tests.generators import nested_case
from tests.seeds import iterations, seeds

SEEDS = range(20)  # instance generation only: quick
SOLVED = seeds(SEEDS, quick=5)  # instances solved by CP-SAT


def _instance(
    lessons: list[dict[str, Any]],
    *,
    periods: int = 1,
    rooms: int = 1,
    weights: Any = NO_SOFT,
) -> Instance:
    """One day (MON), ``periods`` periods in one block, groups and teachers named by the
    lessons, ``rooms`` rooms of 30, one subject."""
    groups = sorted({ls["group_id"] for ls in lessons})
    teachers = sorted({ls["teacher_id"] for ls in lessons})
    return Instance.model_validate(
        {
            "grid": {
                "days": ["MON"],
                "periods": [
                    {"start": f"{8 + p:02d}:00", "end": f"{8 + p:02d}:50", "starts_block": p == 0}
                    for p in range(periods)
                ],
            },
            "teachers": [{"id": t, "name": t} for t in teachers],
            "rooms": [{"id": f"R{i}", "name": f"R{i}", "capacity": 30} for i in range(rooms)],
            "sections": [{"id": g, "name": g} for g in groups],
            "groups": [{"id": g, "name": g, "section_id": g, "size": 20} for g in groups],
            "subjects": [{"id": "S", "name": "S"}],
            "lessons": [{"subject_id": "S", "sessions_per_week": 0, **ls} for ls in lessons],
            "weights": weights.model_dump(),
        }
    )


def _q(lesson_id: str, group: str, teacher: str, count: int = 1) -> dict[str, Any]:
    return {
        "id": lesson_id,
        "group_id": group,
        "teacher_id": teacher,
        "fortnightly_sessions": count,
    }


def _a(
    lesson: str, index: int, start: int, room: str = "R0", week: Week | None = None
) -> Assignment:
    return Assignment(
        lesson_id=lesson,
        session_index=index,
        day=Day.MON,
        start_period=start,
        room_id=room,
        week=week,
    )


# --- data ----------------------------------------------------------------------------------


def test_a_lesson_needs_a_session() -> None:
    base = {"id": "L", "group_id": "G", "subject_id": "S", "teacher_id": "T"}

    with pytest.raises(ValidationError) as exc:
        Lesson.model_validate({**base, "sessions_per_week": 0})

    # Same error, on the same field, as before fortnightly sessions existed.
    assert [(e["type"], e["loc"]) for e in exc.value.errors()] == [
        ("greater_than", ("sessions_per_week",))
    ]
    only_q = Lesson.model_validate({**base, "sessions_per_week": 0, "fortnightly_sessions": 1})
    assert only_q.session_count == 1


def test_the_cycle_has_two_weeks_only_with_fortnightly_sessions(mini_instance: Instance) -> None:
    assert mini_instance.cycle == (Week.A,)
    assert _instance([_q("Q1", "G", "T")]).cycle == (Week.A, Week.B)


# --- solver ---------------------------------------------------------------------------------


def test_two_fortnightly_sessions_share_a_slot_in_weeks_a_and_b() -> None:
    """One slot, one room, one group: possible only with one session in A, one in B."""
    instance = _instance([_q("Q1", "G", "T1"), _q("Q2", "G", "T2")])

    result = solve(instance, time_limit_s=10, num_workers=1)

    assert result.status is SolveStatus.OPTIMAL
    assert sorted((a.lesson_id, a.week) for a in result.assignments) == [
        ("Q1", Week.A),  # symmetry broken: the first fortnightly lesson has week A
        ("Q2", Week.B),
    ]
    assert verify(instance, result.assignments) == []


def test_a_weekly_session_holds_its_slot_in_both_weeks() -> None:
    weekly = {"id": "W", "group_id": "G", "teacher_id": "T1", "sessions_per_week": 1}
    instance = _instance([weekly, _q("Q1", "G", "T2")])

    result = solve(instance, time_limit_s=10, num_workers=1)

    assert result.status is SolveStatus.INFEASIBLE


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_one_room_serves_week_a_and_week_b(mode: SolveMode) -> None:
    """Two groups, two teachers, one room, one slot: the room hosts Q1 in A and Q2 in B."""
    instance = _instance([_q("Q1", "G1", "T1"), _q("Q2", "G2", "T2")])

    result = solve(instance, time_limit_s=10, num_workers=1, mode=mode)

    assert result.status is SolveStatus.OPTIMAL
    assert {a.week for a in result.assignments} == {Week.A, Week.B}
    assert {a.room_id for a in result.assignments} == {"R0"}


def test_a_lesson_has_at_most_one_session_a_day_in_each_week() -> None:
    """Two fortnightly sessions on one day: one in A and one in B, never both in A."""
    instance = _instance([_q("Q", "G", "T", count=2)], periods=2)

    result = solve(instance, time_limit_s=10, num_workers=1)

    assert result.status is SolveStatus.OPTIMAL
    assert sorted(str(a.week) for a in result.assignments) == ["A", "B"]
    assert [a.session_index for a in result.assignments] == [0, 1]


# --- verifier -------------------------------------------------------------------------------


def test_verify_checks_each_week() -> None:
    instance = _instance([_q("Q1", "G", "T1"), _q("Q2", "G", "T2")], rooms=2)

    assert verify(instance, [_a("Q1", 0, 0, week=Week.A), _a("Q2", 0, 0, "R1", Week.B)]) == []
    clash = verify(instance, [_a("Q1", 0, 0, week=Week.A), _a("Q2", 0, 0, "R1", Week.A)])
    assert [(v.kind, v.message) for v in clash] == [
        (
            ViolationKind.GROUP_CONFLICT,
            "group 'G' has Q1#0 (week A), Q2#0 (week A) on MON period 0 in week A",
        )
    ]


def test_verify_checks_the_weeks_of_sessions() -> None:
    weekly = {"id": "W", "group_id": "G", "teacher_id": "T1", "sessions_per_week": 1}
    instance = _instance([weekly, _q("Q", "G", "T2")], periods=2, rooms=2)

    violations = verify(instance, [_a("W", 0, 0, week=Week.A), _a("Q", 0, 1, "R1")])

    assert [v.kind for v in violations] == [ViolationKind.BAD_WEEK] * 2
    assert "W#0 (week A): a weekly session is held in every week" in violations[0].message
    assert "Q#0: a fortnightly session needs its week" in violations[1].message


def test_a_weekly_session_conflicts_in_both_weeks() -> None:
    weekly = {"id": "W", "group_id": "G", "teacher_id": "T1", "sessions_per_week": 1}
    instance = _instance([weekly, _q("Q", "G", "T2")], rooms=2)

    violations = verify(instance, [_a("W", 0, 0), _a("Q", 0, 0, "R1", Week.B)])

    assert [v.message for v in violations] == [
        "group 'G' has W#0, Q#0 (week B) on MON period 0 in week B"
    ]


# --- score ----------------------------------------------------------------------------------


def test_score_counts_each_week_and_shows_the_average() -> None:
    """W1 at 0 and W2 at 2 leave a gap at 1 in both weeks; Q at 1 fills it in week A only."""
    weekly = [
        {"id": "W1", "group_id": "G", "teacher_id": "T1", "sessions_per_week": 1},
        {"id": "W2", "group_id": "G", "teacher_id": "T2", "sessions_per_week": 1},
    ]
    with_q = _instance(
        [*weekly, _q("Q", "G", "T3")], periods=3, rooms=3, weights=only(group_gap=10)
    )
    without_q = _instance(weekly, periods=3, rooms=2, weights=only(group_gap=10))
    sessions = [_a("W1", 0, 0), _a("W2", 0, 2, "R1")]

    one_week = score(without_q, sessions)
    assert (one_week.weeks, one_week.total, one_week.per_week) == (1, 10, 10)
    assert one_week.penalties[0].week is None

    # Q not placed in the gap: the gap is in both weeks, listed once, counted twice.
    both = score(with_q, [*sessions, _a("Q", 0, 1, "R2", Week.A)][:2])
    assert (both.weeks, both.total, both.per_week) == (2, 20, 10)
    (gap,) = both.criteria
    assert (gap.criterion, gap.count, gap.count_a, gap.count_b) == (Criterion.GROUP_GAP, 2, 1, 1)
    assert [p.week for p in both.penalties] == [None]

    filled = score(with_q, [*sessions, _a("Q", 0, 1, "R2", Week.A)])
    assert (filled.total, filled.per_week) == (10, 5)
    assert [(p.week, p.message) for p in filled.penalties] == [
        (Week.B, "group 'G' has a gap on MON period 1 in week B")
    ]


def test_avoided_slot_costs_once_per_week_held() -> None:
    instance = Instance.model_validate(
        {
            **_instance([_q("Q", "G", "T")]).model_dump(),
            "teachers": [{"id": "T", "name": "T", "avoid": [{"day": "MON", "period": 0}]}],
            "weights": only(teacher_avoid=4).model_dump(),
        }
    )

    report = score(instance, [_a("Q", 0, 0, week=Week.B)])

    assert (report.total, report.per_week) == (4, 2)


# --- random planted instances ------------------------------------------------------------


@pytest.mark.parametrize("seed", SEEDS)
def test_planted_fortnightly_solution_is_valid(seed: int) -> None:
    case = nested_case(seed, fortnightly=True)

    assert any(ls.fortnightly_sessions for ls in case.instance.lessons)
    assert verify(case.instance, case.solution) == []


@pytest.mark.slow
@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
@pytest.mark.parametrize("seed", SOLVED)
def test_random_fortnightly_instance_is_solved_verified_and_scored(
    seed: int, mode: SolveMode
) -> None:
    case = nested_case(seed, fortnightly=True)

    result = solve(case.instance, time_limit_s=10, seed=seed, mode=mode)

    assert result.status.has_solution, result.status
    assert verify(case.instance, result.assignments) == []
    assert result.score == score(case.instance, result.assignments)
    assert result.score.weeks == 2
    assert result.objective_value is not None and result.best_bound is not None
    if result.status is SolveStatus.OPTIMAL:
        assert result.objective_value == result.score.total
    else:
        assert result.objective_value >= result.score.total
    assert result.objective_value <= score(case.instance, case.solution).total


@pytest.mark.slow
@pytest.mark.parametrize("seed", SOLVED)
def test_room_capacity_per_week_is_exact_for_single_period_sessions(seed: int) -> None:
    """Hall's condition per week and slot: phase 2 always finds rooms, a weekly session
    keeping one room in both weeks."""
    case = nested_case(seed, max_duration=1, fortnightly=True)

    result = solve(case.instance, time_limit_s=10, seed=seed, mode=SolveMode.TWO_PHASE)

    assert result.status.has_solution, result
    assert result.reason is None
    assert verify(case.instance, result.assignments) == []


# Time to prove the optimum, pinned to 2 cores (the CI runner of a private repository), per
# mode: seeds 0, 2, 3, 4, 6, 7 under 3 s; seed 1 6 to 9 s; seed 5 32 to 46 s. Pushes run
# three of the quick ones (limit 20 s); seeds 1 and 5 run in the full (nightly) run with a
# wide limit: a solve stops as soon as its optimum is proved.
_HARD_WITH_WEEKS = {1, 5}


@pytest.mark.slow
@pytest.mark.parametrize("seed", seeds(range(8), quick=[0, 2, 3]))
def test_two_phase_and_direct_reach_the_same_optimum_with_weeks(seed: int) -> None:
    case = nested_case(seed, fortnightly=True)
    limit = 600 if seed in _HARD_WITH_WEEKS else 20

    two = solve(case.instance, time_limit_s=limit, seed=seed, mode=SolveMode.TWO_PHASE)
    direct = solve(case.instance, time_limit_s=limit, seed=seed, mode=SolveMode.DIRECT)

    assert two.status is direct.status is SolveStatus.OPTIMAL
    assert two.objective_value == direct.objective_value


@pytest.mark.slow
def test_per_week_hall_condition_is_exact_brute_force() -> None:
    """Rooms of one kind on one slot, weekly sessions W (one room for both weeks),
    fortnightly sessions A and B: Hall's condition in each week is enough."""

    def hall(rooms: list[int], sizes: list[int]) -> bool:
        return all(sum(s >= t for s in sizes) <= sum(c >= t for c in rooms) for t in set(sizes))

    def assignable(rooms: list[int], w: list[int], a: list[int], b: list[int]) -> bool:
        for chosen in itertools.permutations(range(len(rooms)), len(w)):
            if all(rooms[r] >= s for r, s in zip(chosen, w, strict=True)):
                free = [c for i, c in enumerate(rooms) if i not in chosen]
                if hall(free, a) and hall(free, b):  # exact for one week (nested sets)
                    return True
        return False

    rng = random.Random(0)
    checked = 0
    draws = iterations(full=20_000, quick=2_000)
    for _ in range(draws):
        n = rng.randint(1, 5)
        rooms = [rng.choice([10, 20, 30, 40, 50]) for _ in range(n)]
        w, a, b = (
            [rng.choice([5, 15, 25, 35, 45]) for _ in range(rng.randint(0, n))] for _ in "wab"
        )
        if hall(rooms, w + a) and hall(rooms, w + b):
            checked += 1
            assert assignable(rooms, w, a, b), (rooms, w, a, b)
    assert checked > draws // 7
