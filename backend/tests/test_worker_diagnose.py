"""The diagnosis stored with a run without a timetable (worker.diagnose)."""

from typing import Any

from solver.models import Day, Instance
from solver.result import SolveStatus
from solver.scenario import Change, DaySlot, SetWeight, TeacherUnavailable, scenario_instance
from worker.diagnose import budgeted, diagnosis_data

ALL_DAYS = tuple(DaySlot(day=d) for d in (Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI))


def test_a_scenario_names_its_blocking_change_first(mini_data: dict[str, Any]) -> None:
    changes: list[Change] = [
        SetWeight(criterion="saturday", value=2),
        TeacherUnavailable(teacher_id="T1", slots=ALL_DAYS),
    ]
    instance = scenario_instance(mini_data, changes)

    def feasible(i: Instance) -> bool:  # T1 is off on Friday in the base already
        t1 = next(t for t in i.teachers if t.id == "T1")
        return all(s.day is Day.FRI for s in t1.unavailable)

    data = diagnosis_data(instance, SolveStatus.INFEASIBLE, (mini_data, changes), feasible)
    assert data["proved"] is True
    assert [c["code"] for c in data["causes"]][:2] == ["changes", "teacher_overload"]
    assert data["causes"][0]["changes"] == [1]
    assert len(data["causes"]) <= 3


def test_time_out_is_not_a_proof(mini_instance: Instance) -> None:
    data = diagnosis_data(mini_instance, SolveStatus.UNKNOWN)
    assert data == {"proved": False, "causes": []}


def test_the_budget_stops_the_tests() -> None:
    now = [0.0]
    calls: list[int] = []

    def feasible(_: Instance) -> bool:
        calls.append(1)
        now[0] += 40
        return True

    check = budgeted(feasible, 60, clock=lambda: now[0])
    results = [check(None) for _ in range(3)]  # type: ignore[arg-type]
    assert results == [True, True, None]
    assert len(calls) == 2
