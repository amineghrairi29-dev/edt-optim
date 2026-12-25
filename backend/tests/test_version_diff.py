"""Changes between two versions (app.versions.diff): pure, no database."""

from typing import Any

from app.versions.diff import ChangeKind, diff, for_audience, for_group, for_teacher, lessons_of
from solver.models import Day, Instance, Week
from solver.result import Assignment


def instance(**changes: Any) -> Instance:
    """A section S with groups G1 (subgroups G1a, G1b) and G2; lessons on each level."""
    data: dict[str, Any] = {
        "grid": {
            "days": ["MON", "TUE"],
            "periods": [
                {"start": f"{8 + i:02d}:00", "end": f"{8 + i:02d}:50", "starts_block": i == 0}
                for i in range(4)
            ],
        },
        "teachers": [{"id": t, "name": t} for t in ("T1", "T2", "T3")],
        "sections": [{"id": "S", "name": "S"}],
        "groups": [
            {"id": "G1", "name": "G1", "section_id": "S"},
            {"id": "G2", "name": "G2", "section_id": "S", "size": 20},
        ],
        "subgroups": [
            {"id": "G1a", "name": "G1a", "group_id": "G1", "size": 10},
            {"id": "G1b", "name": "G1b", "group_id": "G1", "size": 10},
        ],
        "rooms": [{"id": r, "name": r, "capacity": 60} for r in ("R1", "R2", "R3")],
        "subjects": [{"id": "M", "name": "M"}],
        "lessons": [
            {"id": "LG2", "group_id": "G2", "subject_id": "M", "teacher_id": "T1",
             "sessions_per_week": 2},
            {"id": "LS", "section_id": "S", "subject_id": "M", "teacher_id": "T2",
             "sessions_per_week": 1},
            {"id": "LA", "subgroup_id": "G1a", "subject_id": "M", "teacher_id": "T3",
             "sessions_per_week": 0, "fortnightly_sessions": 1},
        ],
    }  # fmt: skip
    data.update(changes)
    return Instance.model_validate(data)


def a(
    lesson: str, index: int, day: str, start: int, room: str, week: str | None = None
) -> Assignment:
    return Assignment(
        lesson_id=lesson,
        session_index=index,
        day=Day(day),
        start_period=start,
        room_id=room,
        week=Week(week) if week else None,
    )


BASE = [
    a("LG2", 0, "MON", 0, "R1"),
    a("LG2", 1, "TUE", 0, "R1"),
    a("LS", 0, "MON", 1, "R2"),
    a("LA", 0, "TUE", 2, "R3", "A"),
]


def replace(items: list[Assignment], lesson: str, index: int, **kw: Any) -> list[Assignment]:
    return [
        x.model_copy(update=kw) if (x.lesson_id, x.session_index) == (lesson, index) else x
        for x in items
    ]


def test_identical_versions_have_no_change() -> None:
    assert diff(instance(), BASE, instance(), BASE) == []


def test_session_numbers_swapped_by_a_new_solve_are_no_change() -> None:
    swapped = replace(BASE, "LG2", 0, day=Day.TUE)
    swapped = replace(swapped, "LG2", 1, day=Day.MON)
    assert diff(instance(), BASE, instance(), swapped) == []


def test_a_move() -> None:
    [change] = diff(
        instance(), BASE, instance(), replace(BASE, "LS", 0, day=Day.TUE, start_period=3)
    )
    assert change.kind is ChangeKind.CHANGED
    assert (change.moved, change.room_changed, change.teacher_changed) == (True, False, False)
    assert change.before is not None and change.after is not None
    assert change.before.slot() == (Day.MON, 1, None)
    assert change.after.slot() == (Day.TUE, 3, None)


def test_a_room_change() -> None:
    [change] = diff(instance(), BASE, instance(), replace(BASE, "LG2", 1, room_id="R2"))
    assert (change.moved, change.room_changed, change.teacher_changed) == (False, True, False)
    assert change.teacher_ids == ("T1",)


def test_a_move_and_a_room_change_at_once() -> None:
    after = replace(BASE, "LG2", 1, start_period=2, room_id="R3")
    [change] = diff(instance(), BASE, instance(), after)
    assert (change.moved, change.room_changed) == (True, True)


def test_a_week_change_is_a_move() -> None:
    [change] = diff(instance(), BASE, instance(), replace(BASE, "LA", 0, week=Week.B))
    assert change.moved and change.after is not None and change.after.week is Week.B


def test_a_teacher_change_touches_every_session_of_the_lesson() -> None:
    old = instance()
    lessons = [
        x.model_copy(update={"teacher_id": "T3"}) if x.id == "LG2" else x for x in old.lessons
    ]
    changes = diff(old, BASE, old.model_copy(update={"lessons": lessons}), BASE)
    assert [c.lesson_id for c in changes] == ["LG2", "LG2"]
    assert all(c.teacher_changed and not c.moved and not c.room_changed for c in changes)
    assert all(c.teacher_ids == ("T1", "T3") for c in changes)
    # Both teachers see it: the old one loses the sessions, the new one gets them.
    assert for_teacher(changes, "T1") == changes == for_teacher(changes, "T3")
    assert for_teacher(changes, "T2") == []


def test_the_closest_sessions_are_paired() -> None:
    # Monday's session moves within Monday: one change, not two crossed ones.
    [change] = diff(instance(), BASE, instance(), replace(BASE, "LG2", 0, start_period=1))
    assert change.before is not None and change.after is not None
    assert (change.before.day, change.after.day) == (Day.MON, Day.MON)


def test_added_and_removed_sessions() -> None:
    old = instance()
    new = old.model_copy(update={"lessons": [x for x in old.lessons if x.id != "LS"]})
    [removed] = diff(old, BASE, new, [x for x in BASE if x.lesson_id != "LS"])
    assert removed.kind is ChangeKind.REMOVED and removed.after is None
    [added] = diff(new, [x for x in BASE if x.lesson_id != "LS"], old, BASE)
    assert added.kind is ChangeKind.ADDED and added.before is None
    assert added.group_ids == ("G1", "G2")  # a section lesson concerns all its groups


def test_groups_of_a_change() -> None:
    moves = replace(BASE, "LA", 0, start_period=0)
    moves = replace(moves, "LG2", 0, start_period=3)
    changes = diff(instance(), BASE, instance(), moves)
    by_lesson = {c.lesson_id: c for c in changes}
    assert by_lesson["LA"].group_ids == ("G1",)  # a subgroup's lesson: its group
    assert by_lesson["LG2"].group_ids == ("G2",)
    assert [c.lesson_id for c in for_group(changes, "G1")] == ["LA"]
    assert [c.lesson_id for c in for_group(changes, "G2")] == ["LG2"]


def test_lessons_of_a_group_and_of_a_subgroup() -> None:
    sections = {"LS"}
    assert lessons_of(instance(), "G2") == {"LG2"} | sections
    assert lessons_of(instance(), "G1") == {"LA"} | sections
    assert lessons_of(instance(), "G1", "G1a") == {"LA"} | sections
    assert lessons_of(instance(), "G1", "G1b") == sections  # not the other subgroup's
    assert lessons_of(instance(), "nope") == set()


def test_changes_for_a_subgroup() -> None:
    moved = replace(BASE, "LA", 0, week=Week.B)
    moved = replace(moved, "LS", 0, room_id="R1")
    changes = diff(instance(), BASE, instance(), moved)
    assert {c.lesson_id for c in for_audience(changes, instance(), instance(), "G1")} == {
        "LA",
        "LS",
    }
    assert [c.lesson_id for c in for_audience(changes, instance(), instance(), "G1", "G1b")] == [
        "LS"
    ]
    assert [c.lesson_id for c in for_audience(changes, instance(), instance(), "G2")] == ["LS"]


def test_a_lesson_of_the_old_version_only_still_counts() -> None:
    new = instance(lessons=[x for x in instance().model_dump()["lessons"] if x["id"] != "LA"])
    changes = diff(instance(), BASE, new, [x for x in BASE if x.lesson_id != "LA"])
    assert [(c.lesson_id, c.kind) for c in for_audience(changes, instance(), new, "G1", "G1a")] == [
        ("LA", ChangeKind.REMOVED)
    ]
