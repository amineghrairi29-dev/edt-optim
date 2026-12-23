"""Nested audiences (section > group > subgroup) and session kinds.

Model and validation first, then what the solver, the checker and the score do with them.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from solver.cpsat import solve
from solver.models import (
    LESSON_AUDIENCE_ERROR,
    Atom,
    AudienceRef,
    Audiences,
    Day,
    Instance,
    IssueCode,
    SessionKind,
    TimeSlot,
    consistency_issues,
    lesson_room_kind,
)
from solver.result import Assignment, Criterion, SolveMode, SolveStatus
from solver.score import score
from solver.verify import ViolationKind, verify
from tests.builders import NO_SOFT, only

Data = dict[str, Any]


def nested(*, periods: int = 2, days: tuple[str, ...] = ("MON",)) -> Data:
    """Section L1 (G1 split in A/B, G2 whole), a lecture hall, two rooms and two labs."""
    return {
        "grid": {
            "days": list(days),
            "periods": [
                {"start": f"{8 + p:02d}:00", "end": f"{8 + p:02d}:50", "starts_block": p == 0}
                for p in range(periods)
            ],
        },
        "teachers": [{"id": f"T{i}", "name": f"T{i}"} for i in range(1, 5)],
        "rooms": [
            {"id": "AMPHI", "name": "Amphi", "capacity": 120, "kind": "amphi"},
            {"id": "R1", "name": "Salle 1", "capacity": 40},
            {"id": "R2", "name": "Salle 2", "capacity": 40},
            {"id": "LAB1", "name": "Labo 1", "capacity": 20, "kind": "lab_info"},
            {"id": "LAB2", "name": "Labo 2", "capacity": 20, "kind": "lab_info"},
        ],
        "sections": [{"id": "L1", "name": "L1 Gestion"}],
        "groups": [
            {"id": "G1", "name": "Groupe 1", "section_id": "L1"},
            {"id": "G2", "name": "Groupe 2", "section_id": "L1", "size": 30},
        ],
        "subgroups": [
            {"id": "G1A", "name": "A", "group_id": "G1", "size": 15},
            {"id": "G1B", "name": "B", "group_id": "G1", "size": 16},
        ],
        "subjects": [{"id": "S", "name": "Matière"}],
        "lessons": [],
        "weights": NO_SOFT.model_dump(),
    }


def lesson(lesson_id: str, teacher: str, kind: str, *, sessions: int = 1, **audience: str) -> Data:
    return {
        "id": lesson_id,
        "subject_id": "S",
        "teacher_id": teacher,
        "kind": kind,
        "sessions_per_week": sessions,
        **audience,
    }


def issue_codes(data: Data) -> set[tuple[IssueCode, str, str]]:
    with pytest.raises(ValidationError) as exc:
        Instance.model_validate(data)
    return {(i.code, i.entity, i.id) for i in consistency_issues(exc.value)}


# --- model -------------------------------------------------------------------------------


def test_nested_instance_is_valid() -> None:
    data = nested()
    data["lessons"] = [
        lesson("CM", "T1", "C", section_id="L1"),
        lesson("TD", "T2", "TD", group_id="G2"),
        lesson("TP", "T3", "TP", subgroup_id="G1A"),
    ]
    instance = Instance.model_validate(data)

    assert [ls.audience for ls in instance.lessons] == [
        AudienceRef("section", "L1"),
        AudienceRef("group", "G2"),
        AudienceRef("subgroup", "G1A"),
    ]
    assert instance.lessons[2].kind is SessionKind.TP


def test_audiences_expand_to_atoms() -> None:
    data = nested()
    data["sections"][0]["unavailable"] = [{"day": "MON", "period": 0}]
    data["groups"][0]["unavailable"] = [{"day": "MON", "period": 1}]
    data["subgroups"][1]["unavailable"] = [{"day": "MON", "period": 1}]
    audiences = Audiences(Instance.model_validate(data))

    section = audiences.resolve(AudienceRef("section", "L1"))
    assert section is not None
    assert section.atoms == (Atom("subgroup", "G1A"), Atom("subgroup", "G1B"), Atom("group", "G2"))
    assert section.size == 15 + 16 + 30

    group = audiences.resolve(AudienceRef("group", "G1"))
    assert group is not None
    assert group.size == 31
    # The section's slot is inherited by every atom, the group's by its subgroups.
    assert group.unavailable == {TimeSlot(day=Day.MON, period=0), TimeSlot(day=Day.MON, period=1)}

    g2 = audiences.resolve(AudienceRef("group", "G2"))
    assert g2 is not None
    assert g2.atoms == (Atom("group", "G2"),)
    assert g2.unavailable == {TimeSlot(day=Day.MON, period=0)}

    assert audiences.resolve(AudienceRef("subgroup", "NOPE")) is None
    assert audiences.atoms() == [
        Atom("subgroup", "G1A"),
        Atom("subgroup", "G1B"),
        Atom("group", "G2"),
    ]


def test_group_without_section_is_its_own_section(mini_data: Data) -> None:
    # Data from before sections: still valid, each group alone.
    instance = Instance.model_validate(mini_data)

    assert instance.sections == ()
    assert all(g.section_id is None for g in instance.groups)
    assert all(ls.kind is SessionKind.TD for ls in instance.lessons)


def test_room_kind_precedence() -> None:
    data = nested()
    data["subjects"] = [
        {"id": "S", "name": "Plain"},
        {"id": "ALL", "name": "All kinds", "room_kind": "lab_info"},
        {"id": "LANG", "name": "Language", "room_kind": "standard", "room_kinds": {"TD": "lab"}},
    ]
    data["rooms"].append({"id": "LANGLAB", "name": "Labo langues", "capacity": 40, "kind": "lab"})
    data["session_room_kinds"] = {"CI": "amphi"}
    data["lessons"] = [
        lesson("C", "T1", "C", section_id="L1"),
        lesson("CI", "T1", "CI", group_id="G2"),
        {**lesson("TD_ALL", "T1", "TD", subgroup_id="G1A"), "subject_id": "ALL"},
        {**lesson("TD_LANG", "T1", "TD", group_id="G2"), "subject_id": "LANG"},
        {**lesson("C_LANG", "T1", "C", group_id="G2"), "subject_id": "LANG"},
        {**lesson("OWN", "T1", "C", group_id="G2"), "subject_id": "LANG", "room_kind": "amphi"},
    ]
    instance = Instance.model_validate(data)
    subjects = {s.id: s for s in instance.subjects}
    kinds = {
        ls.id: lesson_room_kind(instance, ls, subjects[ls.subject_id]) for ls in instance.lessons
    }

    assert kinds == {
        "C": "amphi",  # establishment default for C
        "CI": "amphi",  # establishment default, changed
        "TD_ALL": "lab_info",  # subject, every kind
        "TD_LANG": "lab",  # subject, this kind first
        "C_LANG": "standard",  # subject, every kind (no entry for C)
        "OWN": "amphi",  # lesson first
    }


# --- validation ---------------------------------------------------------------------------


@pytest.mark.parametrize("given", [{}, {"group_id": "G2", "subgroup_id": "G1A"}])
def test_lesson_targets_exactly_one_audience(given: dict[str, str]) -> None:
    data = nested()
    data["lessons"] = [lesson("L", "T1", "TD") | given]

    with pytest.raises(ValidationError) as exc:
        Instance.model_validate(data)

    assert [e["type"] for e in exc.value.errors()] == [LESSON_AUDIENCE_ERROR]


def test_audience_references_are_checked() -> None:
    data = nested()
    data["groups"].append({"id": "G3", "name": "G3", "section_id": "NOPE", "size": 10})
    data["subgroups"].append({"id": "XA", "name": "A", "group_id": "NOPE", "size": 10})
    data["lessons"] = [
        lesson("L1", "T1", "C", section_id="NOPE"),
        lesson("L2", "T1", "TD", group_id="NOPE"),
        lesson("L3", "T1", "TP", subgroup_id="NOPE"),
    ]

    assert issue_codes(data) == {
        (IssueCode.UNKNOWN_SECTION, "group", "G3"),
        (IssueCode.UNKNOWN_GROUP, "subgroup", "XA"),
        (IssueCode.UNKNOWN_SECTION, "lesson", "L1"),
        (IssueCode.UNKNOWN_GROUP, "lesson", "L2"),
        (IssueCode.UNKNOWN_SUBGROUP, "lesson", "L3"),
    }


def test_group_size_rules() -> None:
    data = nested()
    data["groups"][0]["size"] = 31  # G1 has subgroups
    del data["groups"][1]["size"]  # G2 has none

    assert issue_codes(data) == {
        (IssueCode.GROUP_SIZE_WITH_SUBGROUPS, "group", "G1"),
        (IssueCode.GROUP_SIZE_MISSING, "group", "G2"),
    }


def test_new_entities_are_checked_like_the_others() -> None:
    data = nested()
    data["sections"].append({"id": "L1", "name": "Twice"})
    data["subgroups"].append({"id": "G1A", "name": "Twice", "group_id": "G1", "size": 1})
    data["sections"][0]["unavailable"] = [{"day": "TUE", "period": 0}]

    assert issue_codes(data) == {
        (IssueCode.DUPLICATE_ID, "section", "L1"),
        (IssueCode.DUPLICATE_ID, "subgroup", "G1A"),
        (IssueCode.SLOT_OUTSIDE_GRID, "section", "L1"),
    }


def test_empty_section_cannot_be_taught() -> None:
    data = nested()
    data["sections"].append({"id": "EMPTY", "name": "Sans groupe"})
    data["lessons"] = [lesson("L", "T1", "C", section_id="EMPTY")]

    assert issue_codes(data) == {(IssueCode.EMPTY_AUDIENCE, "lesson", "L")}


def test_room_must_hold_the_whole_audience() -> None:
    data = nested()
    data["rooms"][0]["capacity"] = 60  # the section has 61 students
    data["lessons"] = [lesson("CM", "T1", "C", section_id="L1")]

    (found,) = issue_codes(data)
    assert found == (IssueCode.NO_COMPATIBLE_ROOM, "lesson", "CM")


# --- solving ------------------------------------------------------------------------------


def _solve(data: Data, mode: SolveMode = SolveMode.AUTO) -> tuple[Instance, list[Assignment]]:
    instance = Instance.model_validate(data)
    result = solve(instance, time_limit_s=10, num_workers=1, mode=mode)
    assert result.status is SolveStatus.OPTIMAL, result
    assert verify(instance, result.assignments) == []
    return instance, list(result.assignments)


@pytest.mark.parametrize("mode", [SolveMode.TWO_PHASE, SolveMode.DIRECT])
def test_practicals_of_two_subgroups_share_a_slot(mode: SolveMode) -> None:
    # One period: the practicals of A and B can only be placed in parallel.
    data = nested(periods=1)
    data["lessons"] = [
        lesson("TPA", "T1", "TP", subgroup_id="G1A"),
        lesson("TPB", "T2", "TP", subgroup_id="G1B"),
        lesson("TD2", "T3", "TD", group_id="G2"),
    ]

    _, assignments = _solve(data, mode)
    rooms = {a.lesson_id: a.room_id for a in assignments}

    assert {rooms["TPA"], rooms["TPB"]} == {"LAB1", "LAB2"}
    assert rooms["TD2"] in {"R1", "R2"}


@pytest.mark.parametrize(
    "other",
    [
        lesson("X", "T2", "TD", group_id="G1"),  # G1 contains A
        lesson("X", "T2", "TP", subgroup_id="G1A"),  # same subgroup
        lesson("X", "T2", "C", section_id="L1"),  # the section contains A
    ],
)
def test_sessions_sharing_an_atom_never_overlap(other: Data) -> None:
    data = nested(periods=1)
    data["rooms"].append({"id": "AMPHI2", "name": "Amphi 2", "capacity": 120, "kind": "amphi"})
    data["lessons"] = [lesson("TPA", "T1", "TP", subgroup_id="G1A"), other]

    result = solve(Instance.model_validate(data), time_limit_s=10, num_workers=1)

    assert result.status is SolveStatus.INFEASIBLE


def test_section_lecture_takes_the_whole_section() -> None:
    data = nested(periods=2)
    data["lessons"] = [
        lesson("CM", "T1", "C", section_id="L1"),
        lesson("TD2", "T2", "TD", group_id="G2"),
        lesson("TPB", "T3", "TP", subgroup_id="G1B"),
    ]

    _, assignments = _solve(data)
    by_lesson = {a.lesson_id: a for a in assignments}

    assert by_lesson["CM"].room_id == "AMPHI"
    assert by_lesson["CM"].start_period != by_lesson["TD2"].start_period
    assert by_lesson["CM"].start_period != by_lesson["TPB"].start_period
    # TD of G2 and TP of G1B share no atom: in parallel in the other period.
    assert by_lesson["TD2"].start_period == by_lesson["TPB"].start_period


def test_inherited_unavailability_is_respected() -> None:
    data = nested(periods=2)
    data["groups"][0]["unavailable"] = [{"day": "MON", "period": 0}]
    data["lessons"] = [lesson("TPA", "T1", "TP", subgroup_id="G1A")]

    _, (a,) = _solve(data)

    assert a.start_period == 1


def test_student_gaps_are_counted_per_subgroup() -> None:
    # Periods 0..2. A has a practical at 0 and the group's tutorial at 2: a gap at 1 for A,
    # none for B (only the tutorial). Counted per atom, not per group.
    data = nested(periods=3)
    data["weights"] = only(group_gap=10).model_dump()
    data["lessons"] = [
        lesson("TPA", "T1", "TP", subgroup_id="G1A"),
        lesson("TD1", "T2", "TD", group_id="G1"),
    ]
    instance = Instance.model_validate(data)
    planted = [
        Assignment(lesson_id="TPA", session_index=0, day=Day.MON, start_period=0, room_id="LAB1"),
        Assignment(lesson_id="TD1", session_index=0, day=Day.MON, start_period=2, room_id="R1"),
    ]

    report = score(instance, planted)

    (gap,) = report.penalties
    assert gap.criterion is Criterion.GROUP_GAP
    assert (gap.group_id, gap.subgroup_id, gap.period) == ("G1", "G1A", 1)

    result = solve(instance, time_limit_s=10, num_workers=1)
    assert result.status is SolveStatus.OPTIMAL
    assert result.score is not None
    assert result.objective_value == result.score.total == 0


def test_verify_reports_a_clash_inside_the_section() -> None:
    data = nested(periods=2)
    data["lessons"] = [
        lesson("CM", "T1", "C", section_id="L1"),
        lesson("TPB", "T2", "TP", subgroup_id="G1B"),
    ]
    instance = Instance.model_validate(data)
    clash = [
        Assignment(lesson_id="CM", session_index=0, day=Day.MON, start_period=0, room_id="AMPHI"),
        Assignment(lesson_id="TPB", session_index=0, day=Day.MON, start_period=0, room_id="LAB1"),
    ]

    violations = verify(instance, clash)

    assert [v.kind for v in violations] == [ViolationKind.GROUP_CONFLICT]
    assert "subgroup 'G1B'" in violations[0].message


def test_verify_checks_the_audience_size_and_inherited_slots() -> None:
    data = nested(periods=2)
    data["sections"][0]["unavailable"] = [{"day": "MON", "period": 0}]
    data["lessons"] = [lesson("TD1", "T1", "TD", group_id="G1")]
    instance = Instance.model_validate(data)
    wrong = [
        Assignment(lesson_id="TD1", session_index=0, day=Day.MON, start_period=0, room_id="LAB1"),
    ]

    messages = [v.message for v in verify(instance, wrong)]

    assert any("needs 'standard'" in m for m in messages)
    assert any("capacity 20 < audience size 31" in m for m in messages)
    assert any("section 'L1' is unavailable" in m for m in messages)
