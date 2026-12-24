"""Soft criteria in the CP-SAT model.

Each tiny instance has an obvious best timetable: one session is forced by an
unavailability, and the solver must place the other one where the criterion is not hit.
"""

import pytest

from solver.cpsat import solve
from solver.models import Day, Instance, Weights
from solver.result import Assignment, Criterion, SolveResult, SolveStatus
from solver.verify import verify
from tests.builders import ALL_SOFT, NO_SOFT, only, slots, tiny


def _solve(instance: Instance) -> SolveResult:
    result = solve(instance, time_limit_s=10, num_workers=1)
    assert result.status is SolveStatus.OPTIMAL
    assert verify(instance, result.assignments) == []
    assert result.score is not None
    assert result.objective_value == result.score.total
    return result


def _placed(result: SolveResult, lesson_id: str) -> list[Assignment]:
    return [a for a in result.assignments if a.lesson_id == lesson_id]


def test_group_gap_is_avoided() -> None:
    # A is forced to period 2 (T1 is off at 0 and 1); B must take 1, not 0.
    instance = tiny(
        lessons=[("A", "G", "T1", 1), ("B", "G", "T2", 1)],
        teachers={"T1": {"unavailable": slots(("MON", 0), ("MON", 1))}},
        weights=only(group_gap=1),
    )

    result = _solve(instance)

    assert _placed(result, "B")[0].start_period == 1
    assert result.objective_value == 0


def test_teacher_gap_is_avoided() -> None:
    # A is forced to period 2 (G1 is off at 0 and 1); B, same teacher, must take 1.
    instance = tiny(
        lessons=[("A", "G1", "T", 1), ("B", "G2", "T", 1)],
        groups={"G1": {"unavailable": slots(("MON", 0), ("MON", 1))}},
        weights=only(teacher_gap=1),
    )

    result = _solve(instance)

    assert _placed(result, "B")[0].start_period == 1
    assert result.objective_value == 0


def test_teacher_days_are_minimised() -> None:
    # A is forced to MON (G1 is off on TUE); B, same teacher, must also go on MON.
    instance = tiny(
        lessons=[("A", "G1", "T", 1), ("B", "G2", "T", 1)],
        days=("MON", "TUE"),
        blocks=(2,),
        groups={"G1": {"unavailable": slots(("TUE", 0), ("TUE", 1))}},
        weights=only(teacher_day=1),
    )

    result = _solve(instance)

    assert _placed(result, "B")[0].day is Day.MON
    assert result.objective_value == 1


def test_avoided_slot_is_left_free() -> None:
    instance = tiny(
        lessons=[("A", "G", "T", 1)],
        blocks=(2,),
        teachers={"T": {"avoid": slots(("MON", 0))}},
        weights=only(teacher_avoid=1),
    )

    result = _solve(instance)

    assert _placed(result, "A")[0].start_period == 1
    assert result.objective_value == 0


def test_sessions_are_spread_over_non_consecutive_days() -> None:
    instance = tiny(
        lessons=[("A", "G", "T", 2)],
        days=("MON", "TUE", "WED"),
        blocks=(1,),
        weights=only(lesson_spread=1),
    )

    result = _solve(instance)

    assert [a.day for a in _placed(result, "A")] == [Day.MON, Day.WED]
    assert result.objective_value == 0


def test_last_period_is_left_free() -> None:
    instance = tiny(lessons=[("A", "G", "T", 1)], blocks=(1, 1), weights=only(late_slot=1))

    result = _solve(instance)

    assert _placed(result, "A")[0].start_period == 0
    assert result.objective_value == 0


def test_saturday_is_left_free() -> None:
    instance = tiny(lessons=[("A", "G", "T", 1)], days=("SAT", "MON"), weights=only(saturday=1))

    result = _solve(instance)

    assert _placed(result, "A")[0].day is Day.MON
    assert result.objective_value == 0


def test_late_and_saturday_penalties_add_up() -> None:
    # Two double sessions, Saturday only, periods 0-1 and 2-3 of one block: one of them
    # ends the day. 2 x 2 Saturday periods x 3, plus one late session x 5.
    instance = tiny(
        lessons=[("A", "G", "T", 1, 2), ("B", "G", "T", 1, 2)],
        days=("SAT",),
        blocks=(4,),
        weights=only(late_slot=5, saturday=3),
    )

    result = _solve(instance)

    assert result.objective_value == result.best_bound == 4 * 3 + 5
    assert result.score is not None
    assert result.score.total == 17


def test_unavoidable_penalty_is_paid_and_reported() -> None:
    # Two sessions on two days: they can only be consecutive.
    instance = tiny(
        lessons=[("A", "G", "T", 2)],
        days=("MON", "TUE"),
        blocks=(1,),
        weights=only(lesson_spread=5),
    )

    result = _solve(instance)

    assert result.objective_value == 5
    assert result.best_bound == 5
    assert result.score is not None
    assert [p.message for p in result.score.penalties] == [
        "lesson 'A' has sessions on consecutive days MON and TUE"
    ]


def test_mini_objective_matches_score(mini_instance: Instance) -> None:
    result = _solve(mini_instance.model_copy(update={"weights": ALL_SOFT}))

    assert result.best_bound == result.objective_value
    assert result.score is not None
    assert {c.criterion for c in result.score.criteria} == set(Criterion)


def test_no_soft_weight_means_no_objective(mini_instance: Instance) -> None:
    result = _solve(mini_instance.model_copy(update={"weights": NO_SOFT}))

    assert result.objective_value == 0
    assert result.score is not None
    assert result.score.criteria == ()


_SINGLE = {
    Criterion.GROUP_GAP: "group_gap",
    Criterion.TEACHER_GAP: "teacher_gap",
    Criterion.TEACHER_DAY: "teacher_day",
    Criterion.TEACHER_AVOID: "teacher_avoid",
    Criterion.LESSON_SPREAD: "lesson_spread",
    Criterion.LATE_SLOT: "late_slot",
    Criterion.SATURDAY: "saturday",
}


@pytest.mark.parametrize("criterion", list(Criterion))
def test_zero_weight_criterion_is_absent_from_report(
    mini_instance: Instance, criterion: Criterion
) -> None:
    weights = ALL_SOFT.model_copy(update={_SINGLE[criterion]: 0})

    result = _solve(mini_instance.model_copy(update={"weights": weights}))

    assert result.score is not None
    assert criterion not in {c.criterion for c in result.score.criteria}
    assert criterion not in {p.criterion for p in result.score.penalties}


def test_zero_weight_criteria_create_nothing(mini_instance: Instance) -> None:
    """Each criterion adds its own variables and constraints, and nothing when off."""

    def size(weights: Weights) -> tuple[int, int]:
        stats = solve(mini_instance.model_copy(update={"weights": weights}), time_limit_s=10).stats
        return stats.num_variables, stats.num_constraints

    base = size(NO_SOFT)
    added = [size(only(**{field: 1})) for field in _SINGLE.values()]
    full = size(ALL_SOFT)

    assert full[0] - base[0] == sum(a[0] - base[0] for a in added)
    assert full[1] - base[1] == sum(a[1] - base[1] for a in added)


def test_zero_avoid_weight_ignores_avoid_slots(mini_instance: Instance) -> None:
    weights = Weights(teacher_avoid=0)
    with_avoid = mini_instance.model_copy(update={"weights": weights})
    without_avoid = mini_instance.model_copy(
        update={
            "weights": weights,
            "teachers": tuple(
                t.model_copy(update={"avoid": frozenset()}) for t in mini_instance.teachers
            ),
        }
    )

    a = solve(with_avoid, time_limit_s=10, num_workers=1)
    b = solve(without_avoid, time_limit_s=10, num_workers=1)

    assert a.stats == b.stats
    assert a.objective_value == b.objective_value
    assert a.assignments == b.assignments
