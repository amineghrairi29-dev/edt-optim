"""Semester volumes: hours per semester become rhythms through the rhythm table."""

from collections.abc import Mapping
from typing import Any

import pytest
from pydantic import ValidationError

from solver.cpsat import solve
from solver.models import (
    DEFAULT_RHYTHMS,
    Instance,
    IssueCode,
    Lesson,
    Semester,
    consistency_issues,
)


def _with_volumes(data: dict[str, Any], volumes: Mapping[str, float]) -> dict[str, Any]:
    """The lessons of ``data`` given in hours instead of sessions a week."""
    lessons = []
    for lesson in data["lessons"]:
        lesson = dict(lesson)
        if lesson["id"] in volumes:
            del lesson["sessions_per_week"]
            lesson["volume_h"] = volumes[lesson["id"]]
        lessons.append(lesson)
    return {**data, "lessons": lessons}


def _rhythm(instance: Instance, lesson_id: str) -> tuple[int, int]:
    lesson = next(ls for ls in instance.lessons if ls.id == lesson_id)
    return lesson.sessions_per_week, lesson.fortnightly_sessions


def test_default_table_follows_the_observed_rule_and_marks_computed_lines() -> None:
    table = {r.volume_h: (r.sessions_per_week, r.fortnightly_sessions) for r in DEFAULT_RHYTHMS}

    assert table == {
        7: (0, 1),
        10.5: (0, 1),
        14: (0, 1),
        21: (1, 0),
        31.5: (1, 1),
        42: (2, 0),
        63: (3, 0),
    }
    assert sorted(r.volume_h for r in DEFAULT_RHYTHMS if r.to_confirm) == [10.5, 31.5, 63]
    assert Semester().weeks == 14 and Semester().period_hours == 1.5


def test_volumes_become_rhythms(mini_data: dict[str, Any]) -> None:
    # L1: 42 h -> 2 a week; L2: 14 h -> fortnightly; L4: 31.5 h -> 1 + Q;
    # L3 lasts two periods: 42 h -> the 21 h line -> 1 a week.
    instance = Instance.model_validate(
        _with_volumes(mini_data, {"L1": 42, "L2": 14, "L4": 31.5, "L3": 42})
    )

    assert _rhythm(instance, "L1") == (2, 0)
    assert _rhythm(instance, "L2") == (0, 1)
    assert _rhythm(instance, "L4") == (1, 1)
    assert _rhythm(instance, "L3") == (1, 0)
    assert _rhythm(instance, "L5") == (2, 0)  # still in sessions a week
    assert next(ls for ls in instance.lessons if ls.id == "L1").volume_h == 42


def test_the_volume_wins_over_given_sessions(mini_data: dict[str, Any]) -> None:
    data = _with_volumes(mini_data, {"L1": 21})
    data["lessons"][0] |= {"sessions_per_week": 5, "fortnightly_sessions": 3}

    assert _rhythm(Instance.model_validate(data), "L1") == (1, 0)


def test_an_unknown_volume_is_a_clear_error(mini_data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError) as exc:
        Instance.model_validate(_with_volumes(mini_data, {"L1": 25, "L3": 15}))

    issues = consistency_issues(exc.value)
    assert [(i.code, i.id) for i in issues] == [
        (IssueCode.VOLUME_NO_RHYTHM, "L1"),
        (IssueCode.VOLUME_NO_RHYTHM, "L3"),
    ]
    assert issues[0].message == (
        "lesson 'L1': no rhythm for 25 h per semester in sessions of 1 period(s); "
        "the rhythm table accepts 7, 10.5, 14, 21, 31.5, 42, 63 h"
    )
    # L3 lasts two periods: the accepted volumes double.
    assert "accepts 14, 21, 28, 42, 63, 84, 126 h" in issues[1].message


def test_the_table_belongs_to_the_establishment(mini_data: dict[str, Any]) -> None:
    data = _with_volumes(mini_data, {"L1": 30})
    data["semester"] = {
        "weeks": 15,
        "period_hours": 1,
        "rhythms": [{"volume_h": 30, "sessions_per_week": 2}],
    }

    assert _rhythm(Instance.model_validate(data), "L1") == (2, 0)


def test_a_table_line_needs_a_session_and_a_volume_appears_once() -> None:
    with pytest.raises(ValidationError) as exc:
        Semester.model_validate({"rhythms": [{"volume_h": 21, "sessions_per_week": 0}]})
    assert [e["type"] for e in exc.value.errors()] == ["rhythm_no_session"]

    twice = [{"volume_h": 21, "sessions_per_week": 1}, {"volume_h": 21, "sessions_per_week": 2}]
    with pytest.raises(ValidationError) as exc:
        Semester.model_validate({"rhythms": twice})
    assert [e["type"] for e in exc.value.errors()] == ["duplicate_volume"]


def test_volumes_are_whole_quarters_of_an_hour() -> None:
    base = {"id": "L", "group_id": "G", "subject_id": "S", "teacher_id": "T"}

    assert Lesson.model_validate({**base, "volume_h": 17.5}).volume_h == 17.5
    with pytest.raises(ValidationError) as exc:
        Lesson.model_validate({**base, "volume_h": 13.3})
    assert [e["type"] for e in exc.value.errors()] == ["multiple_of"]


def test_a_lesson_alone_waits_for_the_table() -> None:
    """Outside an instance there is no table yet: the sessions stay 0 until then."""
    lesson = Lesson.model_validate(
        {"id": "L", "group_id": "G", "subject_id": "S", "teacher_id": "T", "volume_h": 42}
    )

    assert (lesson.sessions_per_week, lesson.fortnightly_sessions) == (0, 0)


def test_data_without_volumes_is_unchanged(mini_data: dict[str, Any]) -> None:
    instance = Instance.model_validate(mini_data)

    assert instance.semester == Semester()
    assert all(ls.volume_h is None for ls in instance.lessons)


def test_volumes_solve_like_the_same_rhythms(mini_data: dict[str, Any]) -> None:
    """mini.json with every lesson in hours: same rhythms, so the same optimum."""
    volumes = {"L1": 42, "L2": 42, "L3": 42, "L4": 42, "L5": 42, "L6": 42}
    in_hours = Instance.model_validate(_with_volumes(mini_data, volumes))

    a = solve(Instance.model_validate(mini_data), time_limit_s=10, num_workers=1)
    b = solve(in_hours, time_limit_s=10, num_workers=1)

    assert a.objective_value == b.objective_value
    assert a.assignments == b.assignments
