"""The verifier against hand-written timetables for mini.json.

The valid timetable below is checked by hand:
- G1 has MON 0-1, TUE 0-1, WED 0-1; G2 has MON 2-3, TUE 2-3, WED 2-3.
- T1 (off Friday) teaches MON/TUE 0 and 2; T2 MON/TUE 1 and 3; T3 (off MON 0-1) WED.
- R1 is used once per period on MON and TUE; LAB on WED.
Each broken case changes one or two entries of it.
"""

from collections.abc import Callable
from typing import Any

import pytest

from solver.models import Day, Instance, Week
from solver.result import Assignment
from solver.verify import ViolationKind, verify

Solution = list[Assignment]


def _a(lesson: str, index: int, day: str, start: int, room: str) -> Assignment:
    return Assignment(
        lesson_id=lesson, session_index=index, day=Day(day), start_period=start, room_id=room
    )


VALID: Solution = [
    _a("L1", 0, "MON", 0, "R1"),
    _a("L1", 1, "TUE", 0, "R1"),
    _a("L2", 0, "MON", 1, "R1"),
    _a("L2", 1, "TUE", 1, "R1"),
    _a("L3", 0, "WED", 0, "LAB"),
    _a("L4", 0, "MON", 2, "R1"),
    _a("L4", 1, "TUE", 2, "R1"),
    _a("L5", 0, "MON", 3, "R1"),
    _a("L5", 1, "TUE", 3, "R1"),
    _a("L6", 0, "WED", 2, "LAB"),
]


def _move(lesson: str, index: int, **changes: Any) -> Callable[[Solution], Solution]:
    def mutate(sol: Solution) -> Solution:
        return [
            a.model_copy(update=changes) if (a.lesson_id, a.session_index) == (lesson, index) else a
            for a in sol
        ]

    return mutate


def _drop(lesson: str, index: int) -> Callable[[Solution], Solution]:
    return lambda sol: [a for a in sol if (a.lesson_id, a.session_index) != (lesson, index)]


def _add(extra: Assignment) -> Callable[[Solution], Solution]:
    return lambda sol: [*sol, extra]


BROKEN: list[tuple[str, Callable[[Solution], Solution], ViolationKind, str]] = [
    (
        "unknown_lesson",
        _move("L1", 0, lesson_id="L99"),
        ViolationKind.UNKNOWN_REFERENCE,
        "unknown lesson 'L99'",
    ),
    (
        "unknown_room",
        _move("L1", 0, room_id="R99"),
        ViolationKind.UNKNOWN_REFERENCE,
        "unknown room 'R99'",
    ),
    (
        "bad_session_index",
        _move("L3", 0, session_index=1),
        ViolationKind.BAD_SESSION_INDEX,
        "L3#1: lesson has only 1 sessions per week",
    ),
    ("missing_session", _drop("L1", 1), ViolationKind.MISSING_SESSION, "L1#1: not placed"),
    (
        "duplicate_session",
        _add(_a("L1", 1, "THU", 0, "R1")),
        ViolationKind.DUPLICATE_SESSION,
        "L1#1: placed 2 times",
    ),
    (
        "day_outside_grid",
        _move("L1", 1, day=Day.SAT),
        ViolationKind.OUTSIDE_GRID,
        "L1#1: SAT periods 0-0 are not all in the grid",
    ),
    (
        "period_outside_grid",
        _move("L1", 1, start_period=4),
        ViolationKind.OUTSIDE_GRID,
        "L1#1: TUE periods 4-4 are not all in the grid",
    ),
    (
        "double_session_past_end_of_day",
        _move("L3", 0, start_period=3),
        ViolationKind.OUTSIDE_GRID,
        "L3#0: WED periods 3-4 are not all in the grid",
    ),
    (
        "crosses_break",
        _move("L3", 0, day=Day.THU, start_period=1),
        ViolationKind.CROSSES_BREAK,
        "L3#0: THU periods 1-2 span the break before period 2",
    ),
    (
        "wrong_room_kind",
        _move("L3", 0, room_id="R1"),
        ViolationKind.ROOM_INCOMPATIBLE,
        "room 'R1' is 'standard', the lesson needs 'lab_info'",
    ),
    (
        "teacher_unavailable",
        _move("L1", 0, day=Day.FRI),
        ViolationKind.UNAVAILABLE,
        "L1#0: teacher 'T1' is unavailable on FRI period 0",
    ),
    (
        "teacher_conflict",
        _move("L4", 0, start_period=0),
        ViolationKind.TEACHER_CONFLICT,
        "teacher 'T1' has L1#0, L4#0 on MON period 0",
    ),
    (
        "group_conflict",
        _move("L2", 0, start_period=0),
        ViolationKind.GROUP_CONFLICT,
        "group 'G1' has L1#0, L2#0 on MON period 0",
    ),
    (
        "room_conflict",
        _move("L5", 0, start_period=0),
        ViolationKind.ROOM_CONFLICT,
        "room 'R1' has L1#0, L5#0 on MON period 0",
    ),
    (
        "room_conflict_on_second_period",
        _move("L6", 0, day=Day.WED, start_period=1),
        ViolationKind.ROOM_CONFLICT,
        "room 'LAB' has L3#0, L6#0 on WED period 1",
    ),
    (
        "same_day_repeat",
        _move("L1", 1, day=Day.MON, start_period=3),
        ViolationKind.SAME_DAY_REPEAT,
        "lesson 'L1' has 2 sessions on MON: L1#0, L1#1",
    ),
    (
        "weekly_session_with_a_week",
        _move("L1", 0, week=Week.A),
        ViolationKind.BAD_WEEK,
        "L1#0 (week A): a weekly session is held in every week",
    ),
]


def test_valid_solution_has_no_violation(mini_instance: Instance) -> None:
    assert verify(mini_instance, VALID) == []


@pytest.mark.parametrize(
    ("mutate", "kind", "message"),
    [pytest.param(m, k, msg, id=name) for name, m, k, msg in BROKEN],
)
def test_broken_solution_is_detected(
    mini_instance: Instance,
    mutate: Callable[[Solution], Solution],
    kind: ViolationKind,
    message: str,
) -> None:
    violations = verify(mini_instance, mutate(VALID))

    assert any(v.kind is kind and message in v.message for v in violations), violations


def test_every_violation_kind_is_covered() -> None:
    # CLOSED_SLOT needs a grid with closed slots: see test_closed_slot_is_detected.
    covered = {kind for _, _, kind, _ in BROKEN} | {ViolationKind.CLOSED_SLOT}
    assert covered == set(ViolationKind)


def test_closed_slot_is_detected(mini_data: dict[str, Any]) -> None:
    # VALID uses MON periods 0-3; closing MON 3 hits L5#0, closing FRI hits nothing.
    mini_data["grid"]["closed"] = [{"day": "MON", "period": 3}, {"day": "FRI", "period": 0}]
    instance = Instance.model_validate(mini_data)

    violations = verify(instance, VALID)

    assert [(v.kind, v.message) for v in violations] == [
        (ViolationKind.CLOSED_SLOT, "L5#0: the establishment is closed on MON period 3")
    ]


def test_room_too_small_is_detected(mini_data: dict[str, Any]) -> None:
    mini_data["rooms"].append({"id": "LAB2", "name": "Labo 2", "capacity": 30, "kind": "lab_info"})
    mini_data["groups"][0]["size"] = 26  # G1 no longer fits in LAB (24)
    instance = Instance.model_validate(mini_data)

    violations = verify(instance, VALID)

    assert [v.kind for v in violations] == [ViolationKind.ROOM_INCOMPATIBLE]
    assert "room 'LAB' capacity 24 < audience size 26" in violations[0].message


def test_group_and_room_unavailability_are_detected(mini_data: dict[str, Any]) -> None:
    mini_data["groups"][1]["unavailable"] = [{"day": "MON", "period": 2}]
    mini_data["rooms"][1]["unavailable"] = [{"day": "WED", "period": 1}]
    instance = Instance.model_validate(mini_data)

    messages = [v.message for v in verify(instance, VALID)]

    assert messages == [
        "L3#0: room 'LAB' is unavailable on WED period 1",
        "L4#0: group 'G2' is unavailable on MON period 2",
    ]


def test_empty_timetable_reports_every_missing_session(mini_instance: Instance) -> None:
    violations = verify(mini_instance, [])

    assert len(violations) == sum(ls.sessions_per_week for ls in mini_instance.lessons)
    assert {v.kind for v in violations} == {ViolationKind.MISSING_SESSION}
