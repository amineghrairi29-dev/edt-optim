"""Why no timetable: sure counts, and the scenario changes that block (solver.diagnosis)."""

from typing import Any

from solver.diagnosis import (
    CauseCode,
    blocking_changes,
    prechecks,
    satisfaction,
    solver_feasibility,
)
from solver.models import Day, Instance, TimeSlot
from solver.scenario import (
    Change,
    DaySlot,
    RemoveRoom,
    SetWeight,
    TeacherUnavailable,
    scenario_instance,
)

ALL_DAYS = tuple(DaySlot(day=d) for d in (Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI))


def test_a_feasible_instance_has_no_sure_cause(mini_instance: Instance) -> None:
    assert prechecks(mini_instance) == []


def test_a_teacher_off_all_week(mini_data: dict[str, Any]) -> None:
    instance = scenario_instance(mini_data, [TeacherUnavailable(teacher_id="T1", slots=ALL_DAYS)])
    causes = prechecks(instance)
    assert causes[0].code is CauseCode.TEACHER_OVERLOAD
    assert (causes[0].id, causes[0].available) == ("T1", 0)
    assert causes[0].needed > 0
    # Its lessons have nowhere to go either (at most three causes in all).
    assert {c.code for c in causes[1:]} <= {CauseCode.NO_SLOT, CauseCode.TEACHER_OVERLOAD}
    assert len(causes) <= 3


def test_a_kind_of_room_too_rare(mini_data: dict[str, Any]) -> None:
    lab = next(r for r in mini_data["rooms"] if r["id"] == "LAB")
    lab["unavailable"] = [
        {"day": d, "period": p} for d in ("MON", "TUE", "WED", "THU", "FRI") for p in range(4)
    ][1:]  # one period left
    causes = prechecks(Instance.model_validate(mini_data))
    shortage = next(c for c in causes if c.code is CauseCode.ROOM_KIND_SHORTAGE)
    assert (shortage.id, shortage.available) == ("lab_info", 1)


def test_more_sessions_than_days(mini_data: dict[str, Any]) -> None:
    """One session of a lesson a day at most: T1 is off on Friday, 4 days for 5 sessions."""
    mini_data["lessons"][0]["sessions_per_week"] = 5
    cause = prechecks(Instance.model_validate(mini_data))[0]
    assert (cause.code, cause.id, cause.needed, cause.available) == (
        CauseCode.TOO_FEW_SLOTS,
        mini_data["lessons"][0]["id"],
        5,
        4,
    )


def _monday_off(instance: Instance) -> bool:
    t1 = next(t for t in instance.teachers if t.id == "T1")
    return TimeSlot(day=Day.MON, period=0) in t1.unavailable


def test_the_change_that_blocks(mini_data: dict[str, Any]) -> None:
    changes: list[Change] = [
        SetWeight(criterion="saturday", value=3),
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),)),
    ]
    cause = blocking_changes(mini_data, changes, lambda i: not _monday_off(i))
    assert cause is not None
    assert (cause.code, cause.changes, cause.together) == (CauseCode.CHANGES, (1,), False)


def test_changes_that_block_together(mini_data: dict[str, Any]) -> None:
    # Infeasible as soon as T1 is off on Monday or Tuesday: no single removal is enough.
    def feasible(instance: Instance) -> bool:
        t1 = next(t for t in instance.teachers if t.id == "T1")
        return not ({s.day for s in t1.unavailable} & {Day.MON, Day.TUE})

    changes: list[Change] = [
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),)),
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.TUE),)),
    ]
    cause = blocking_changes(mini_data, changes, feasible)
    assert cause is not None
    assert (cause.changes, cause.together) == ((0, 1), True)
    # Undecided (time out) is never taken for a solution.
    assert blocking_changes(mini_data, changes, lambda i: None) is None


def test_an_invalid_scenario_counts_as_blocked(mini_data: dict[str, Any]) -> None:
    # Without the only lab the instance is invalid: removing that change is the fix.
    cause = blocking_changes(mini_data, [RemoveRoom(room_id="LAB")], lambda i: True)
    assert cause is not None and cause.changes == (0,)


def test_the_real_solver_as_oracle(mini_data: dict[str, Any], mini_instance: Instance) -> None:
    check = solver_feasibility(5)
    assert satisfaction(mini_instance).weights.group_gap == 0
    assert check(satisfaction(mini_instance)) is True
    blocked = scenario_instance(mini_data, [TeacherUnavailable(teacher_id="T1", slots=ALL_DAYS)])
    assert check(satisfaction(blocked)) is False
