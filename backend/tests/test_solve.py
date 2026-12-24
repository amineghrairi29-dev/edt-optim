import subprocess
import sys
from typing import Any

import pytest

from solver.cpsat import solve
from solver.domain import build_domains
from solver.models import Day, Instance, TimeSlot
from solver.result import SolveMode, SolveStatus
from solver.verify import verify
from tests.builders import NO_SOFT

Data = dict[str, Any]


def _all_slots_except(data: Data, keep: set[tuple[str, int]]) -> list[dict[str, Any]]:
    n_periods = len(data["grid"]["periods"])
    return [
        {"day": d, "period": p}
        for d in data["grid"]["days"]
        for p in range(n_periods)
        if (d, p) not in keep
    ]


def test_mini_is_solved_without_violation(mini_instance: Instance) -> None:
    result = solve(mini_instance, time_limit_s=10)

    assert result.status is SolveStatus.OPTIMAL
    assert len(result.assignments) == sum(ls.sessions_per_week for ls in mini_instance.lessons)
    assert verify(mini_instance, result.assignments) == []


def test_session_indices_follow_chronological_order(mini_instance: Instance) -> None:
    result = solve(mini_instance, time_limit_s=10)
    week = list(Day)

    for lesson in mini_instance.lessons:
        sessions = [a for a in result.assignments if a.lesson_id == lesson.id]
        assert [a.session_index for a in sessions] == list(range(lesson.sessions_per_week))
        day_positions = [week.index(a.day) for a in sessions]
        assert day_positions == sorted(day_positions)


def test_teacher_with_more_sessions_than_free_slots_is_infeasible(mini_data: Data) -> None:
    # T1 teaches L1 (2 sessions) and L4 (2 sessions) but is free on 3 slots only.
    mini_data["teachers"][0]["unavailable"] = _all_slots_except(
        mini_data, {("MON", 0), ("TUE", 0), ("WED", 0)}
    )
    instance = Instance.model_validate(mini_data)

    result = solve(instance, time_limit_s=10)

    assert result.status is SolveStatus.INFEASIBLE
    assert result.assignments == ()


def test_lesson_without_any_candidate_is_infeasible(mini_data: Data) -> None:
    mini_data["teachers"][2]["unavailable"] = _all_slots_except(mini_data, set())
    mini_data["teachers"][2]["avoid"] = []
    instance = Instance.model_validate(mini_data)

    assert build_domains(instance)["L3"] == []
    assert solve(instance, time_limit_s=10).status is SolveStatus.INFEASIBLE


def test_closed_slots_are_never_used(mini_data: Data) -> None:
    # Every afternoon closed (periods 2-3): the 10 sessions still fit in the mornings.
    days = mini_data["grid"]["days"]
    mini_data["grid"]["closed"] = [{"day": d, "period": p} for d in days for p in (2, 3)]
    instance = Instance.model_validate(mini_data)

    result = solve(instance, time_limit_s=10)

    assert result.status is SolveStatus.OPTIMAL
    assert verify(instance, result.assignments) == []
    assert all(
        c.periods[-1] < 2 for candidates in build_domains(instance).values() for c in candidates
    )


def test_same_seed_single_worker_is_deterministic(mini_instance: Instance) -> None:
    first = solve(mini_instance, time_limit_s=10, seed=42, num_workers=1)
    second = solve(mini_instance, time_limit_s=10, seed=42, num_workers=1)

    assert first.assignments == second.assignments


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_hard_model_has_one_variable_per_candidate(
    mini_instance: Instance, mode: SolveMode
) -> None:
    no_soft = mini_instance.model_copy(update={"weights": NO_SOFT})
    result = solve(no_soft, time_limit_s=10, mode=mode)
    domains = build_domains(mini_instance, with_rooms=mode is SolveMode.DIRECT)
    n_candidates = sum(len(c) for c in domains.values())

    assert result.stats.num_variables == n_candidates
    assert result.stats.num_constraints > 0
    assert result.solve_time_s >= 0


def test_domain_respects_blocks_rooms_and_unavailability(mini_instance: Instance) -> None:
    domains = build_domains(mini_instance)
    t1_off = next(t for t in mini_instance.teachers if t.id == "T1").unavailable
    t3_off = next(t for t in mini_instance.teachers if t.id == "T3").unavailable

    # L3: INFO for G1, duration 2, T3 (off Monday morning), lab only.
    for c in domains["L3"]:
        assert c.room_id == "LAB"
        assert c.start in (0, 2)  # never 1 or 3: that would cross a break or leave the day
        assert all(TimeSlot(day=c.day, period=p) not in t3_off for p in c.periods)
    # L1: MATH for G1 with T1 (off on Friday), standard room only.
    assert all(
        c.room_id == "R1" and TimeSlot(day=c.day, period=c.start) not in t1_off
        for c in domains["L1"]
    )


def test_verify_module_does_not_import_ortools() -> None:
    code = "import sys, solver.verify; assert 'ortools' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)
