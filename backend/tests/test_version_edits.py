"""Manual edits of a draft (app.versions.edits): pure, no database."""

import pytest
from pydantic import ValidationError

from app.versions.edits import Edit, EditError, EditKind, apply_edit, effect, new_violations
from solver.models import Day, Week, Weights
from solver.result import Assignment, Criterion
from solver.score import score
from solver.verify import ViolationKind
from tests.builders import NO_SOFT, slots, tiny

# A (G1, T1) and B (G2, T2) on Monday period 0, C (G3, T3) on period 1; one room each.
# T4 is off on Monday morning; the last period (2) is late.
INSTANCE = tiny(
    lessons=[("A", "G1", "T1", 1), ("B", "G2", "T2", 1), ("C", "G3", "T3", 1)],
    teachers={"T4": {"unavailable": slots(("MON", 0))}},
    weights=NO_SOFT.model_copy(update={"late_slot": 5}),
)
PLACED = [
    Assignment(lesson_id="A", session_index=0, day=Day.MON, start_period=0, room_id="R0"),
    Assignment(lesson_id="B", session_index=0, day=Day.MON, start_period=0, room_id="R1"),
    Assignment(lesson_id="C", session_index=0, day=Day.MON, start_period=1, room_id="R2"),
]


def _kinds(edit: Edit) -> set[ViolationKind]:
    applied = apply_edit(INSTANCE, PLACED, edit)
    return {v.kind for v in new_violations(INSTANCE, PLACED, applied)}


def move(**kw: object) -> Edit:
    return Edit.model_validate({"kind": "move", "lesson_id": "A", "session_index": 0, **kw})


def test_a_move_to_a_free_slot() -> None:
    applied = apply_edit(INSTANCE, PLACED, move(day="MON", start_period=2))
    assert applied.before == {**PLACED[0].model_dump(mode="json"), "teacher_id": "T1"}
    assert applied.after["start_period"] == 2 and applied.after["room_id"] == "R0"
    assert new_violations(INSTANCE, PLACED, applied) == []


def test_a_move_onto_a_busy_room_is_refused() -> None:
    assert _kinds(move(day="MON", start_period=1, room_id="R2")) == {ViolationKind.ROOM_CONFLICT}


def test_a_room_change() -> None:
    edit = Edit(kind=EditKind.ROOM, lesson_id="A", session_index=0, room_id="R2")
    assert _kinds(edit) == set()
    busy = Edit(kind=EditKind.ROOM, lesson_id="A", session_index=0, room_id="R1")
    assert _kinds(busy) == {ViolationKind.ROOM_CONFLICT}


def test_a_new_teacher_is_checked_for_conflicts_and_unavailability() -> None:
    def teacher(t: str) -> Edit:
        return Edit(kind=EditKind.TEACHER, lesson_id="A", session_index=0, teacher_id=t)

    assert _kinds(teacher("T3")) == set()  # T3 teaches at period 1 only
    assert _kinds(teacher("T2")) == {ViolationKind.TEACHER_CONFLICT}  # B, same slot
    assert _kinds(teacher("T4")) == {ViolationKind.UNAVAILABLE}
    applied = apply_edit(INSTANCE, PLACED, teacher("T3"))
    assert applied.assignments == PLACED  # the sessions stay; the lesson changes
    assert next(x for x in applied.instance.lessons if x.id == "A").teacher_id == "T3"
    assert (applied.before["teacher_id"], applied.after["teacher_id"]) == ("T1", "T3")


@pytest.mark.parametrize(
    ("edit", "code"),
    [
        (move(day="MON", start_period=0), "no_change"),
        (Edit(kind=EditKind.ROOM, lesson_id="A", session_index=0, room_id="R9"), "unknown_room"),
        (Edit(kind=EditKind.TEACHER, lesson_id="A", session_index=0, teacher_id="T1"), "no_change"),
        (
            Edit(kind=EditKind.TEACHER, lesson_id="A", session_index=0, teacher_id="T9"),
            "unknown_teacher",
        ),
        (move(session_index=3, day="MON", start_period=2), "unknown_session"),
        (move(day="MON", start_period=2, week="B"), "not_fortnightly"),
    ],
)
def test_edits_that_do_not_apply(edit: Edit, code: str) -> None:
    with pytest.raises(EditError) as error:
        apply_edit(INSTANCE, PLACED, edit)
    assert error.value.code == code


def test_each_kind_takes_its_own_fields() -> None:
    with pytest.raises(ValidationError, match="move: missing start_period"):
        Edit.model_validate({"kind": "move", "lesson_id": "A", "session_index": 0, "day": "MON"})
    with pytest.raises(ValidationError, match="room: unexpected teacher_id"):
        Edit.model_validate(
            {
                "kind": "room",
                "lesson_id": "A",
                "session_index": 0,
                "room_id": "R1",
                "teacher_id": "T1",
            }
        )


def test_a_week_moves_with_a_fortnightly_session() -> None:
    placed = [PLACED[0].model_copy(update={"week": Week.A}), *PLACED[1:]]
    applied = apply_edit(INSTANCE, placed, move(day="MON", start_period=0, week="B"))
    assert applied.after["week"] == "B"


def test_the_effect_on_the_score_per_criterion_and_audience() -> None:
    applied = apply_edit(INSTANCE, PLACED, move(day="MON", start_period=2))
    report = score(INSTANCE, PLACED)
    after, change = effect(INSTANCE, report, applied, "A")
    assert after == score(applied.instance, applied.assignments)
    assert (change.total_before, change.total_after) == (0, 5)
    late = next(c for c in change.criteria if c.criterion is Criterion.LATE_SLOT)
    assert (late.count_before, late.count_after, late.penalty_after) == (0, 1, 5)
    # The late session counts for its teacher and its group: the edited lesson's own.
    assert [
        (a.kind, a.id, a.penalty_before, a.penalty_after, a.edited) for a in change.audiences
    ] == [
        ("teacher", "T1", 0, 5, True),
        ("group", "G1", 0, 5, True),
    ]


def test_a_teacher_change_concerns_both_teachers() -> None:
    weights = Weights(group_gap=0, teacher_gap=0, teacher_day=1, teacher_avoid=0, lesson_spread=0)
    instance = INSTANCE.model_copy(update={"weights": weights})
    applied = apply_edit(
        instance,
        PLACED,
        Edit(kind=EditKind.TEACHER, lesson_id="A", session_index=0, teacher_id="T3"),
    )
    _, change = effect(instance, score(instance, PLACED), applied, "A")
    days = {
        a.id: (a.penalty_before, a.penalty_after) for a in change.audiences if a.kind == "teacher"
    }
    assert days == {"T1": (1, 0), "T3": (1, 1)}  # T1 has no day left; T3 keeps one
    assert (change.total_before, change.total_after) == (3, 2)
