"""Timetable indicators shared by the diagnosis of the studied school, the scenarios and the dashboard."""

from dataclasses import replace

from solver.metrics import Verdict, compare, metrics, room_use, teacher_loads
from solver.models import Day, Instance
from solver.result import Assignment


def _held(lesson: str, day: Day, period: int, room: str, index: int = 0) -> Assignment:
    return Assignment(
        lesson_id=lesson, session_index=index, day=day, start_period=period, room_id=room
    )


SESSIONS = [
    _held("L1", Day.MON, 0, "R1"),  # T1, G1
    _held("L4", Day.MON, 0, "LAB"),
    _held("L1", Day.MON, 2, "R1", 1),  # T1 again on Monday: one gap (period 1)
]


def test_room_use_per_slot(mini_instance: Instance) -> None:
    use = {(u.day, u.period): u for u in room_use(mini_instance, SESSIONS)}
    assert len(use) == 5 * 4
    assert (use[(Day.MON, 0)].used, use[(Day.MON, 0)].open) == (2, 2)
    assert use[(Day.MON, 1)].used == 0
    assert use[(Day.MON, 2)].used == 1


def test_teacher_loads(mini_instance: Instance) -> None:
    t1 = next(t for t in teacher_loads(mini_instance, SESSIONS) if t.teacher_id == "T1")
    lessons = {lesson.id: lesson for lesson in mini_instance.lessons}
    assert lessons["L1"].teacher_id == "T1"
    assert t1.days == 1
    assert t1.periods == 2 * lessons["L1"].duration
    assert t1.gaps == (1 if lessons["L1"].duration == 1 else 0)


def test_compare_against_the_control_with_a_noise_threshold(mini_instance: Instance) -> None:
    control = metrics(mini_instance, SESSIONS)
    near = replace(control, score=control.score * 1.02, late=control.late + 2)
    far = replace(control, score=control.score * 0.9, teacher_days=control.teacher_days + 1)
    near_verdicts = {d.indicator: d.verdict for d in compare(control, near, 0.03)}
    assert near_verdicts["score"] is Verdict.NOT_SIGNIFICANT  # 2 % < 3 %
    assert near_verdicts["late"] is Verdict.WORSE  # 0 -> 2: the scale is at least 1
    assert near_verdicts["room_occupancy"] is Verdict.NEUTRAL
    far_verdicts = {d.indicator: d.verdict for d in compare(control, far, 0.03)}
    assert far_verdicts["score"] is Verdict.BETTER
    assert far_verdicts["teacher_days"] is Verdict.WORSE
    # A stricter threshold: the same 2 % counts.
    assert control.score > 0
    stricter = {d.indicator: d.verdict for d in compare(control, near, 0.01)}
    assert stricter["score"] is Verdict.WORSE
