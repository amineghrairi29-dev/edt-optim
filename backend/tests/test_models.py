from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from solver.models import (
    Day,
    Instance,
    Issue,
    IssueCode,
    TimeGrid,
    TimeSlot,
    Weights,
    consistency_issues,
)

Data = dict[str, Any]


# --- valid cases -------------------------------------------------------------------------


def test_mini_sample_is_valid(mini_data: Data) -> None:
    instance = Instance.model_validate(mini_data)

    assert len(instance.teachers) == 3
    assert len(instance.rooms) == 2
    assert len(instance.groups) == 2
    assert len(instance.subjects) == 3
    assert len(instance.lessons) == 6
    assert instance.grid.days == (Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI)


def test_mini_sample_defaults_and_unavailability(mini_data: Data) -> None:
    instance = Instance.model_validate(mini_data)
    teachers = {t.id: t for t in instance.teachers}

    assert TimeSlot(day=Day.FRI, period=2) in teachers["T1"].unavailable
    assert teachers["T2"].unavailable == frozenset()
    assert instance.rooms[0].kind == "standard"
    assert instance.lessons[0].duration == 1


def test_avoid_and_default_weights(mini_data: Data) -> None:
    instance = Instance.model_validate(mini_data)
    teachers = {t.id: t for t in instance.teachers}

    assert TimeSlot(day=Day.WED, period=3) in teachers["T2"].avoid
    assert teachers["T1"].avoid == frozenset()
    assert instance.weights == Weights()


def test_partial_weights_keep_other_defaults(mini_data: Data) -> None:
    mini_data["weights"] = {"teacher_day": 0}

    weights = Instance.model_validate(mini_data).weights

    assert weights.teacher_day == 0
    assert weights.group_gap == Weights().group_gap


def test_grid_blocks(mini_data: Data) -> None:
    grid = TimeGrid.model_validate(mini_data["grid"])

    assert grid.blocks == ((0, 1), (2, 3))
    assert grid.max_block_size == 2


def test_closed_slots_must_be_in_the_grid(mini_data: Data) -> None:
    mini_data["grid"]["closed"] = [{"day": "SAT", "period": 0}, {"day": "MON", "period": 4}]

    with pytest.raises(ValidationError) as caught:
        TimeGrid.model_validate(mini_data["grid"])

    error = caught.value.errors()[0]
    assert "closed slot MON period 4 is not in the grid" in error["msg"]
    assert error["ctx"]["grid_problems"] == [
        {"kind": "closed_outside_grid", "day": "MON", "period": 4},
        {"kind": "closed_outside_grid", "day": "SAT", "period": 0},
    ]


def test_sunday_is_allowed(mini_data: Data) -> None:
    mini_data["grid"]["days"].append("SUN")

    instance = Instance.model_validate(mini_data)

    assert Day.SUN in instance.grid.days


def test_instance_round_trips_through_json(mini_data: Data) -> None:
    instance = Instance.model_validate(mini_data)

    assert Instance.model_validate_json(instance.model_dump_json()) == instance


def test_models_are_immutable(mini_data: Data) -> None:
    instance = Instance.model_validate(mini_data)

    with pytest.raises(ValidationError):
        instance.teachers[0].name = "Autre"  # type: ignore[misc]


# --- invalid cases -----------------------------------------------------------------------


def _set_lesson(field: str, value: Any) -> Callable[[Data], None]:
    def mutate(d: Data) -> None:
        d["lessons"][0][field] = value

    return mutate


INVALID_CASES: list[tuple[str, Callable[[Data], None], str]] = [
    (
        "duplicate_teacher_id",
        lambda d: d["teachers"].append({"id": "T1", "name": "Copie"}),
        "duplicate teacher id 'T1'",
    ),
    (
        "unknown_teacher",
        _set_lesson("teacher_id", "T99"),
        "unknown teacher 'T99'",
    ),
    (
        "unknown_group",
        _set_lesson("group_id", "G99"),
        "unknown group 'G99'",
    ),
    (
        "unknown_subject",
        _set_lesson("subject_id", "S99"),
        "unknown subject 'S99'",
    ),
    (
        "extra_field",
        lambda d: d["rooms"][0].update(floor=2),
        "Extra inputs are not permitted",
    ),
    (
        "zero_capacity",
        lambda d: d["rooms"][0].update(capacity=0),
        "greater than 0",
    ),
    (
        "zero_sessions_per_week",
        _set_lesson("sessions_per_week", 0),
        "greater than 0",
    ),
    (
        "empty_name",
        lambda d: d["teachers"][0].update(name="   "),
        "at least 1 character",
    ),
    (
        "invalid_id",
        lambda d: d["groups"][0].update(id="G 1"),
        "should match pattern",
    ),
    (
        "unknown_day",
        lambda d: d["grid"]["days"].append("FUNDAY"),
        "Input should be",
    ),
    (
        "duplicate_day",
        lambda d: d["grid"]["days"].append("MON"),
        "duplicate days: MON",
    ),
    (
        "unavailable_period_outside_grid",
        lambda d: d["teachers"][1].update(unavailable=[{"day": "MON", "period": 4}]),
        "teacher 'T2': unavailable slot MON period 4 is outside the grid",
    ),
    (
        "unavailable_day_outside_grid",
        lambda d: d["groups"][0].update(unavailable=[{"day": "SAT", "period": 0}]),
        "group 'G1': unavailable slot SAT period 0 is outside the grid",
    ),
    (
        "period_end_before_start",
        lambda d: d["grid"]["periods"][0].update(end="08:00"),
        "must be after start",
    ),
    (
        "overlapping_periods",
        lambda d: d["grid"]["periods"][1].update(start="09:30"),
        "period 1 starts before period 0 ends",
    ),
    (
        "first_period_not_block_start",
        lambda d: d["grid"]["periods"][0].update(starts_block=False),
        "the first period must start a block",
    ),
    (
        # 4 periods per day, but split 2 + 2 by the lunch break: a 3-period
        # session would have to cross it.
        "duration_spans_break",
        _set_lesson("duration", 3),
        "duration 3 exceeds the largest block (2 periods)",
    ),
    (
        "no_lab_room",
        lambda d: d["rooms"].pop(),
        "lesson 'L3': no room of kind 'lab_info' with capacity >= 22",
    ),
    (
        "group_too_large_for_any_room",
        lambda d: d["groups"][1].update(size=40),
        "lesson 'L4': no room of kind 'standard' with capacity >= 40",
    ),
    (
        "avoid_outside_grid",
        lambda d: d["teachers"][1]["avoid"].append({"day": "SAT", "period": 0}),
        "teacher 'T2': avoided slot SAT period 0 is outside the grid",
    ),
    (
        "avoid_overlaps_unavailable",
        lambda d: d["teachers"][0].update(
            avoid=[{"day": "FRI", "period": 1}, {"day": "MON", "period": 0}]
        ),
        "teacher 'T1': slots both avoided and unavailable: FRI period 1",
    ),
    (
        "negative_weight",
        lambda d: d.update(weights={"group_gap": -1}),
        "greater than or equal to 0",
    ),
    (
        "unknown_weight",
        lambda d: d.update(weights={"room_gap": 3}),
        "Extra inputs are not permitted",
    ),
    (
        "no_rooms",
        lambda d: d.update(rooms=[]),
        "at least 1 item",
    ),
]


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [pytest.param(m, e, id=name) for name, m, e in INVALID_CASES],
)
def test_invalid_instance_is_rejected(
    mini_data: Data, mutate: Callable[[Data], None], expected: str
) -> None:
    mutate(mini_data)

    with pytest.raises(ValidationError) as exc_info:
        Instance.model_validate(mini_data)

    assert expected in str(exc_info.value)


def test_all_errors_are_reported_together(mini_data: Data) -> None:
    mini_data["lessons"][0]["teacher_id"] = "T99"
    mini_data["lessons"][1]["group_id"] = "G99"

    with pytest.raises(ValidationError) as exc_info:
        Instance.model_validate(mini_data)

    message = str(exc_info.value)
    assert "lesson 'L1': unknown teacher 'T99'" in message
    assert "lesson 'L2': unknown group 'G99'" in message


# --- structured consistency issues ------------------------------------------------------


def test_consistency_issues_are_structured(mini_data: Data) -> None:
    mini_data["teachers"][1]["unavailable"] = [{"day": "MON", "period": 4}]
    mini_data["lessons"][0]["teacher_id"] = "T99"

    with pytest.raises(ValidationError) as caught:
        Instance.model_validate(mini_data)

    assert consistency_issues(caught.value) == [
        Issue(
            code=IssueCode.SLOT_OUTSIDE_GRID,
            entity="teacher",
            id="T2",
            message="teacher 'T2': unavailable slot MON period 4 is outside the grid",
        ),
        Issue(
            code=IssueCode.UNKNOWN_TEACHER,
            entity="lesson",
            id="L1",
            message="lesson 'L1': unknown teacher 'T99'",
        ),
    ]
    # The flat message keeps every issue, in the same order.
    assert (
        "teacher 'T2': unavailable slot MON period 4 is outside the grid; "
        "lesson 'L1': unknown teacher 'T99'" in str(caught.value)
    )


def test_field_errors_carry_no_consistency_issue(mini_data: Data) -> None:
    mini_data["rooms"][0]["capacity"] = 0

    with pytest.raises(ValidationError) as caught:
        Instance.model_validate(mini_data)

    assert consistency_issues(caught.value) == []
