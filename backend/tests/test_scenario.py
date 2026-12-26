"""What-if changes: applied on a copy, the base never modified (solver.scenario)."""

import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError

from solver.models import Day, Instance, Room, TimeSlot
from solver.scenario import (
    CHANGES,
    AddGroup,
    AddRoom,
    Change,
    ChangeIssueCode,
    CloseSlot,
    DaySlot,
    OpenSlot,
    RemoveRoom,
    SetWeight,
    TeacherAvoid,
    TeacherUnavailable,
    apply_changes,
    describe,
    pending_changes,
    scenario_instance,
)
from tests.conftest import SAMPLES_DIR


def test_the_base_is_never_modified(mini_data: dict[str, Any]) -> None:
    before = copy.deepcopy(mini_data)
    changes: list[Change] = [
        AddRoom(room=Room(id="R9", name="Salle 9", capacity=40)),
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),)),
        CloseSlot(slot=DaySlot(day=Day.TUE, period=0)),
        SetWeight(criterion="saturday", value=5),
        AddGroup(group_id="G3", name="Groupe 3", like_group_id="G1"),
    ]
    data, issues = apply_changes(mini_data, changes)
    assert issues == []
    assert mini_data == before
    assert data != before


def test_each_change(mini_data: dict[str, Any]) -> None:
    instance = scenario_instance(
        mini_data,
        [
            AddRoom(room=Room(id="R9", name="Salle 9", capacity=40)),
            RemoveRoom(room_id="R1"),
            TeacherUnavailable(teacher_id="T2", slots=(DaySlot(day=Day.THU),)),
            CloseSlot(slot=DaySlot(day=Day.WED, period=3)),
            SetWeight(criterion="late_slot", value=7),
        ],
    )
    assert [r.id for r in instance.rooms] == ["LAB", "R9"]
    t2 = next(t for t in instance.teachers if t.id == "T2")
    assert {TimeSlot(day=Day.THU, period=p) for p in range(4)} <= t2.unavailable
    assert TimeSlot(day=Day.WED, period=3) in instance.grid.closed
    assert instance.weights.late_slot == 7
    assert instance.weights.group_gap == 10  # the others keep their value


def test_open_a_slot_and_a_new_day(mini_data: dict[str, Any]) -> None:
    closed = scenario_instance(mini_data, [CloseSlot(slot=DaySlot(day=Day.MON))])
    assert len(closed.grid.closed) == 4
    reopened = scenario_instance(
        mini_data,
        [CloseSlot(slot=DaySlot(day=Day.MON)), OpenSlot(slot=DaySlot(day=Day.MON, period=1))],
    )
    assert TimeSlot(day=Day.MON, period=1) not in reopened.grid.closed
    assert len(reopened.grid.closed) == 3

    # Saturday morning, outside the grid: the day is added, its other periods closed.
    saturday = scenario_instance(mini_data, [OpenSlot(slot=DaySlot(day=Day.SAT, period=0))])
    assert saturday.grid.days[-1] is Day.SAT
    assert {s for s in saturday.grid.closed if s.day is Day.SAT} == {
        TimeSlot(day=Day.SAT, period=p) for p in (1, 2, 3)
    }


def test_a_group_like_another_with_its_subgroups_and_lessons() -> None:
    nested = json.loads((SAMPLES_DIR / "mini-nested.json").read_text(encoding="utf-8"))
    parents = {s["group_id"] for s in nested["subgroups"]}
    like = next(g for g in nested["groups"] if g["id"] in parents)
    data, issues = apply_changes(
        nested, [AddGroup(group_id="GX", name="Nouveau groupe", like_group_id=like["id"])]
    )
    assert issues == []
    group = next(g for g in data["groups"] if g["id"] == "GX")
    assert group["section_id"] == like["section_id"]
    sources_sub = {s["id"] for s in nested["subgroups"] if s["group_id"] == like["id"]}
    assert {s["id"] for s in data["subgroups"] if s["group_id"] == "GX"} == {
        f"{s}-GX" for s in sources_sub
    }
    sources = [
        lesson
        for lesson in nested["lessons"]
        if lesson.get("group_id") == like["id"] or lesson.get("subgroup_id") in sources_sub
    ]
    copied = [lesson for lesson in data["lessons"] if lesson["id"].endswith("-GX")]
    assert sorted(c["id"] for c in copied) == sorted(f"{s['id']}-GX" for s in sources)
    assert all(
        c["teacher_id"] == s["teacher_id"]
        for c, s in zip(
            sorted(copied, key=lambda x: x["id"]),
            sorted(sources, key=lambda x: x["id"] + "-GX"),
            strict=True,
        )
    )
    # A group size for a group made of subgroups: refused, said why.
    _, issues = apply_changes(
        nested, [AddGroup(group_id="GY", name="Autre", like_group_id=like["id"], size=20)]
    )
    assert [i.code for i in issues] == [ChangeIssueCode.SIZE_WITH_SUBGROUPS]


def test_a_bigger_section_needs_a_bigger_room() -> None:
    """One more group follows the section's lectures: their room must hold it."""
    nested = json.loads((SAMPLES_DIR / "mini-nested.json").read_text(encoding="utf-8"))
    parents = {s["group_id"] for s in nested["subgroups"]}
    like = next(g for g in nested["groups"] if g["id"] in parents)
    with pytest.raises(ValidationError, match="capacity"):
        scenario_instance(
            nested, [AddGroup(group_id="GX", name="Nouveau groupe", like_group_id=like["id"])]
        )


def test_changes_that_cannot_apply_are_reported_and_skipped(mini_data: dict[str, Any]) -> None:
    data, issues = apply_changes(
        mini_data,
        [
            RemoveRoom(room_id="NOPE"),
            AddRoom(room=Room(id="R1", name="Doublon", capacity=10)),
            TeacherUnavailable(teacher_id="T9", slots=(DaySlot(day=Day.MON),)),
            CloseSlot(slot=DaySlot(day=Day.SAT)),
            CloseSlot(slot=DaySlot(day=Day.MON, period=9)),
            AddGroup(group_id="G2", name="Doublon", like_group_id="G1"),
            AddGroup(group_id="G4", name="Groupe 4", like_group_id="G9"),
        ],
    )
    assert [(i.index, i.code) for i in issues] == [
        (0, ChangeIssueCode.UNKNOWN_ROOM),
        (1, ChangeIssueCode.ROOM_EXISTS),
        (2, ChangeIssueCode.UNKNOWN_TEACHER),
        (3, ChangeIssueCode.UNKNOWN_DAY),
        (4, ChangeIssueCode.UNKNOWN_PERIOD),
        (5, ChangeIssueCode.ID_EXISTS),
        (6, ChangeIssueCode.UNKNOWN_GROUP),
    ]
    assert data == mini_data


def test_a_scenario_that_breaks_the_instance_is_refused(mini_data: dict[str, Any]) -> None:
    # The only lab gone: the computing lessons have no room left.
    with pytest.raises(ValidationError, match="lab_info"):
        scenario_instance(mini_data, [RemoveRoom(room_id="LAB")])


def test_changes_come_from_json_by_their_type() -> None:
    changes = CHANGES.validate_python(
        [
            {"type": "remove_room", "room_id": "R1", "label": "Salle 1 en travaux"},
            {"type": "set_weight", "criterion": "saturday", "value": 3},
        ]
    )
    assert isinstance(changes[0], RemoveRoom) and changes[0].label == "Salle 1 en travaux"
    with pytest.raises(ValidationError):
        CHANGES.validate_python([{"type": "set_weight", "criterion": "nope", "value": 1}])
    with pytest.raises(ValidationError):
        CHANGES.validate_python([{"type": "remove_room", "room_id": "R1", "extra": 1}])


def test_a_valid_instance_stays_valid(mini_instance: Instance, mini_data: dict[str, Any]) -> None:
    assert scenario_instance(mini_data, []) == mini_instance


def test_pending_changes_against_the_live_data(mini_data: dict[str, Any]) -> None:
    changes: list[Change] = [
        AddRoom(room=Room(id="R9", name="Salle 9", capacity=40)),  # not in the data
        RemoveRoom(room_id="NOPE"),  # already absent
        CloseSlot(slot=DaySlot(day=Day.MON, period=0)),  # not closed
        SetWeight(criterion="group_gap", value=10),  # the default already
        AddGroup(group_id="G1", name="Groupe 1", like_group_id="G1"),  # exists already
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.FRI),)),  # T1 off Friday
    ]
    assert pending_changes(mini_data, changes) == [0, 2]
    mini_data["rooms"].append({"id": "R9", "name": "Salle 9", "capacity": 40})
    assert pending_changes(mini_data, changes) == [2]
    assert pending_changes({}, changes[:1]) == [0]  # empty data: nothing is held


def test_a_change_is_described_by_its_label_or_its_target() -> None:
    assert describe(RemoveRoom(room_id="R2", label="Sans la grande salle")) == (
        "Sans la grande salle"
    )
    assert describe(RemoveRoom(room_id="R2")) == "remove room R2"
    assert describe(CloseSlot(slot=DaySlot(day=Day.SAT))) == "close SAT"
    unavailable = TeacherUnavailable(
        teacher_id="T1", slots=(DaySlot(day=Day.MON, period=2), DaySlot(day=Day.TUE))
    )
    assert describe(unavailable) == "teacher T1 unavailable: MON period 2, TUE"
    assert describe(AddGroup(group_id="G9", name="G 9", like_group_id="G1")) == (
        "add group G9 like G1"
    )


def test_an_avoided_slot_feeds_the_soft_criterion_not_the_hard_one(
    mini_data: dict[str, Any],
) -> None:
    avoid = TeacherAvoid(teacher_id="T1", slots=(DaySlot(day=Day.TUE, period=1),))
    instance = scenario_instance(mini_data, [avoid])
    teacher = next(t for t in instance.teachers if t.id == "T1")
    assert TimeSlot(day=Day.TUE, period=1) in teacher.avoid
    assert TimeSlot(day=Day.TUE, period=1) not in teacher.unavailable
    assert describe(avoid) == "teacher T1 avoids: TUE period 1"
    assert pending_changes(mini_data, [avoid]) == [0]
    assert pending_changes(json.loads(instance.model_dump_json()), [avoid]) == []
    _, issues = apply_changes(mini_data, [TeacherAvoid(teacher_id="T9", slots=avoid.slots)])
    assert [i.code for i in issues] == [ChangeIssueCode.UNKNOWN_TEACHER]
