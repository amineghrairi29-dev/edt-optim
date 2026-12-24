"""Two-phase solve: exact room capacity, room assignment, fallback and equivalence."""

from collections.abc import Callable
from itertools import pairwise
from typing import Any

import pytest

from bench.realistic import Size, generate
from solver.cpsat import solve
from solver.domain import build_domains
from solver.models import Instance
from solver.result import Progress, SolveMode, SolveReason, SolveStatus
from solver.score import score
from solver.verify import verify
from tests.builders import NO_SOFT, only
from tests.generators import nested_case
from tests.seeds import FULL

MODES = [SolveMode.TWO_PHASE, SolveMode.DIRECT]


def _instance(
    *,
    rooms: list[dict[str, Any]],
    lessons: list[tuple[str, int, int]],
    days: tuple[str, ...] = ("MON",),
    periods: int = 1,
    teachers: dict[str, dict[str, Any]] | None = None,
    groups: dict[str, dict[str, Any]] | None = None,
    weights: Any = NO_SOFT,
) -> Instance:
    """One block of ``periods`` periods per day; ``lessons`` are (id, group size, duration).

    Lesson ``X`` has its own group ``GX`` and teacher ``TX``; ``teachers`` / ``groups``
    add fields to them.
    """
    teachers = teachers or {}
    groups = groups or {}
    return Instance.model_validate(
        {
            "grid": {
                "days": list(days),
                "periods": [
                    {"start": f"{8 + p:02d}:00", "end": f"{8 + p:02d}:50", "starts_block": p == 0}
                    for p in range(periods)
                ],
            },
            "teachers": [
                {"id": f"T{lid}", "name": lid, **teachers.get(f"T{lid}", {})}
                for lid, _, _ in lessons
            ],
            "sections": [{"id": f"G{lid}", "name": lid} for lid, _, _ in lessons],
            "groups": [
                {
                    "id": f"G{lid}",
                    "name": lid,
                    "section_id": f"G{lid}",
                    "size": size,
                    **groups.get(f"G{lid}", {}),
                }
                for lid, size, _ in lessons
            ],
            "rooms": [{"name": r["id"], **r} for r in rooms],
            "subjects": [{"id": "S", "name": "S"}],
            "lessons": [
                {
                    "id": lid,
                    "group_id": f"G{lid}",
                    "subject_id": "S",
                    "teacher_id": f"T{lid}",
                    "sessions_per_week": 1,
                    "duration": duration,
                }
                for lid, _, duration in lessons
            ],
            "weights": weights.model_dump(),
        }
    )


@pytest.mark.parametrize("mode", MODES)
def test_room_unavailability_is_counted_per_slot(mode: SolveMode) -> None:
    rooms = [
        {"id": "R1", "capacity": 30},
        {"id": "R2", "capacity": 30, "unavailable": [{"day": "MON", "period": 0}]},
    ]
    two_lessons = [("A", 20, 1), ("B", 20, 1)]

    blocked = solve(_instance(rooms=rooms, lessons=two_lessons), time_limit_s=10, mode=mode)
    two_days = _instance(rooms=rooms, lessons=two_lessons, days=("MON", "TUE"))
    solved = solve(two_days, time_limit_s=10, mode=mode)

    assert blocked.status is SolveStatus.INFEASIBLE
    assert solved.status is SolveStatus.OPTIMAL
    assert verify(two_days, solved.assignments) == []


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        ((35, 35), SolveStatus.INFEASIBLE),  # both need the big room
        ((35, 15), SolveStatus.OPTIMAL),  # the small group takes the small room
        ((15, 15), SolveStatus.OPTIMAL),
    ],
)
def test_room_capacity_thresholds(
    mode: SolveMode, sizes: tuple[int, int], expected: SolveStatus
) -> None:
    instance = _instance(
        rooms=[{"id": "BIG", "capacity": 40}, {"id": "SMALL", "capacity": 20}],
        lessons=[("A", sizes[0], 1), ("B", sizes[1], 1)],
    )

    result = solve(instance, time_limit_s=10, mode=mode)

    assert result.status is expected
    if expected.has_solution:
        assert verify(instance, result.assignments) == []


def test_slot_domain_has_no_room_and_needs_a_free_room() -> None:
    instance = _instance(
        rooms=[
            {"id": "R1", "capacity": 30, "unavailable": [{"day": "MON", "period": 1}]},
            {"id": "R2", "capacity": 30, "unavailable": [{"day": "MON", "period": 0}]},
        ],
        lessons=[("A", 20, 2), ("B", 20, 1)],
        periods=2,
    )

    slots = build_domains(instance, with_rooms=False)

    # No room is free on both periods for the double session A.
    assert slots["A"] == []
    assert [(c.start, c.room_id) for c in slots["B"]] == [(0, None), (1, None)]


def _fallback_instance() -> Instance:
    """Slots that pass the capacity check but have no room assignment.

    The double session A can only use R1 (R2 is closed in period 1). B's group is too
    big for R2. On MON, both at period 0 pass Hall's condition per slot (2 sessions,
    2 rooms; 1 big group, 1 big room) but both need R1. Avoided TUE slots make the slot
    phase prefer that MON placement (objective 0). The real optimum puts B on TUE: 1.
    """
    tue = [{"day": "TUE", "period": 0}, {"day": "TUE", "period": 1}]
    return _instance(
        rooms=[
            {"id": "R1", "capacity": 40},
            {
                "id": "R2",
                "capacity": 20,
                "unavailable": [{"day": "MON", "period": 1}, {"day": "TUE", "period": 1}],
            },
        ],
        lessons=[("A", 10, 2), ("B", 30, 1)],
        days=("MON", "TUE"),
        periods=2,
        teachers={"TA": {"avoid": tue}, "TB": {"avoid": tue}},
        weights=only(teacher_avoid=1),
    )


def test_room_phase_failure_falls_back_to_direct() -> None:
    instance = _fallback_instance()
    events: list[Progress] = []

    result = solve(instance, time_limit_s=10, num_workers=1, on_solution=events.append)

    assert result.status is SolveStatus.OPTIMAL
    assert result.mode is SolveMode.DIRECT
    assert result.fallback_used
    assert result.reason is None
    assert verify(instance, result.assignments) == []
    assert result.objective_value == score(instance, result.assignments).total == 1
    # Progress: the slot phase reported objective 0, then the direct search restarted.
    assert events[0].mode is SolveMode.TWO_PHASE
    assert events[0].objective_value == 0
    assert events[-1].mode is SolveMode.DIRECT
    assert events[-1].objective_value == 1
    assert all(b.elapsed_s >= a.elapsed_s for a, b in pairwise(events))


def test_strict_two_phase_reports_room_phase_failure() -> None:
    result = solve(_fallback_instance(), time_limit_s=10, mode=SolveMode.TWO_PHASE)

    assert result.status is SolveStatus.UNKNOWN
    assert result.mode is SolveMode.TWO_PHASE
    assert not result.fallback_used
    assert result.reason is SolveReason.ROOM_PHASE_FAILED
    assert result.assignments == ()


def test_direct_solves_the_fallback_case_alone() -> None:
    result = solve(_fallback_instance(), time_limit_s=10, mode=SolveMode.DIRECT)

    assert (result.status, result.objective_value, result.fallback_used) == (
        SolveStatus.OPTIMAL,
        1,
        False,
    )


@pytest.mark.parametrize("mode", [SolveMode.AUTO, SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_result_mode_and_reason(mini_instance: Instance, mode: SolveMode) -> None:
    result = solve(mini_instance, time_limit_s=10, mode=mode)

    expected = SolveMode.DIRECT if mode is SolveMode.DIRECT else SolveMode.TWO_PHASE
    assert (result.mode, result.fallback_used, result.reason) == (expected, False, None)


def test_mini_has_same_optimum_in_both_modes(mini_instance: Instance) -> None:
    results = [solve(mini_instance, time_limit_s=10, mode=mode) for mode in MODES]

    assert all(r.status is SolveStatus.OPTIMAL for r in results)
    assert results[0].objective_value == results[1].objective_value


# Both modes must prove the same optimum. Proving it in DIRECT mode is the slow part, and its
# time depends on the cores. Measured pinned to 2 cores (the CI runner of a private
# repository), 3 runs each, default 8 workers:
# - nested seed 5 (sections, subgroups, every session kind): under 2.5 s in both modes;
# - realistic S seed 2: two-phase 4 s, DIRECT 36 s to over 120 s (10 s on 16 cores). Fewer
#   workers is slower, and Hall's capacity cuts added to DIRECT make it slower too.
# Pushes run the nested case (limit 60 s, 25 times its time). The realistic case runs in the
# full (nightly) run, with a wide limit: a solve stops as soon as its optimum is proved.
EQUIVALENCE: dict[str, tuple[Callable[[], Instance], float]] = {
    "nested-5": (lambda: nested_case(5).instance, 60),
    "realistic-S-2": (lambda: generate(Size.S, seed=2).instance, 600),
}


@pytest.mark.slow
@pytest.mark.parametrize("case", list(EQUIVALENCE) if FULL else ["nested-5"])
def test_same_optimum_in_both_modes(case: str) -> None:
    make, limit = EQUIVALENCE[case]
    instance = make()

    results = [solve(instance, time_limit_s=limit, mode=mode) for mode in MODES]

    assert [r.status for r in results] == [SolveStatus.OPTIMAL, SolveStatus.OPTIMAL]
    assert results[0].objective_value == results[1].objective_value
    assert all(verify(instance, r.assignments) == [] for r in results)
    two, direct = (r.stats.num_variables for r in results)
    # Fewer variables without rooms, as soon as a room kind has several rooms (realistic);
    # the same with one room per kind (nested).
    several = len({r.kind for r in instance.rooms}) < len(instance.rooms)
    assert two < direct if several else two == direct
