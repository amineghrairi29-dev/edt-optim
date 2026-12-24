import subprocess
import sys

from solver.models import Day, Instance
from solver.result import Assignment, Criterion, Penalty, SessionRef
from solver.score import score
from tests.builders import only, slots, tiny
from tests.test_verify import VALID


def _a(lesson: str, index: int, day: str, start: int, room: str = "R0") -> Assignment:
    return Assignment(
        lesson_id=lesson, session_index=index, day=Day(day), start_period=start, room_id=room
    )


def test_hand_written_mini_solution(mini_instance: Instance) -> None:
    # Computed by hand from the VALID timetable (see test_verify.py):
    # - groups: G1 MON/TUE/WED 0-1, G2 MON/TUE/WED 2-3            -> no gap
    # - T1 MON {0, 2}, TUE {0, 2}; T2 MON {1, 3}, TUE {1, 3}       -> 4 teacher gaps
    # - days: T1 MON TUE, T2 MON TUE, T3 WED                       -> 5
    # - T2 avoids MON 3, where L5#0 is                             -> 1
    # - L1, L2, L4, L5 on MON and TUE                              -> 4 spread pairs
    report = score(mini_instance, VALID)
    counts = {c.criterion: c.count for c in report.criteria}

    assert counts == {
        Criterion.GROUP_GAP: 0,
        Criterion.TEACHER_GAP: 4,
        Criterion.TEACHER_DAY: 5,
        Criterion.TEACHER_AVOID: 1,
        Criterion.LESSON_SPREAD: 4,
    }
    assert report.total == 0 * 10 + 4 * 6 + 5 * 8 + 1 * 4 + 4 * 2
    messages = {p.message for p in report.penalties}
    assert "teacher 'T1' has a gap on MON period 1" in messages
    assert "teacher 'T2' has a gap on TUE period 2" in messages
    assert "teacher 'T3' comes on WED" in messages
    assert "teacher 'T2' teaches L5#0 on avoided slot MON period 3" in messages
    assert "lesson 'L1' has sessions on consecutive days MON and TUE" in messages


def _ref(lesson: str, index: int) -> SessionRef:
    return SessionRef(lesson_id=lesson, session_index=index)


def _find(penalties: tuple[Penalty, ...], message: str) -> Penalty:
    return next(p for p in penalties if p.message == message)


def test_penalties_refer_to_their_sessions(mini_instance: Instance) -> None:
    """Each penalty names its resource, slot and sessions, to be shown on a timetable."""
    penalties = score(mini_instance, VALID).penalties

    gap = _find(penalties, "teacher 'T1' has a gap on MON period 1")
    assert (gap.teacher_id, gap.group_id, gap.day, gap.period) == ("T1", None, Day.MON, 1)
    assert gap.sessions == (_ref("L1", 0), _ref("L4", 0))  # just before and after

    day = _find(penalties, "teacher 'T2' comes on TUE")
    assert (day.teacher_id, day.day, day.period) == ("T2", Day.TUE, None)
    assert day.sessions == (_ref("L2", 1), _ref("L5", 1))

    avoid = _find(penalties, "teacher 'T2' teaches L5#0 on avoided slot MON period 3")
    assert (avoid.teacher_id, avoid.day, avoid.period) == ("T2", Day.MON, 3)
    assert avoid.sessions == (_ref("L5", 0),)

    spread = _find(penalties, "lesson 'L1' has sessions on consecutive days MON and TUE")
    assert (spread.lesson_id, spread.day) == ("L1", Day.MON)
    assert spread.sessions == (_ref("L1", 0), _ref("L1", 1))


def test_gap_refers_to_the_sessions_around_it() -> None:
    """A wide gap: every free period refers to the same two sessions, a double one included."""
    instance = tiny(
        lessons=[("A", "G", "T1", 1, 2), ("B", "G", "T2", 1)],
        blocks=(5,),
        weights=only(group_gap=1),
    )

    report = score(instance, [_a("A", 0, "MON", 0), _a("B", 0, "MON", 4, "R1")])

    assert [(p.group_id, p.period, p.sessions) for p in report.penalties] == [
        ("G", 2, (_ref("A", 0), _ref("B", 0))),
        ("G", 3, (_ref("A", 0), _ref("B", 0))),
    ]


def test_lunch_break_alone_is_not_a_gap() -> None:
    instance = tiny(
        lessons=[("A", "G", "T1", 1), ("B", "G", "T2", 1)],
        blocks=(2, 2),
        weights=only(group_gap=1),
    )

    report = score(instance, [_a("A", 0, "MON", 1), _a("B", 0, "MON", 2, "R1")])

    assert report.total == 0


def test_free_periods_around_lunch_are_gaps() -> None:
    instance = tiny(
        lessons=[("A", "G", "T1", 1), ("B", "G", "T2", 1)],
        blocks=(2, 2),
        weights=only(group_gap=1),
    )

    report = score(instance, [_a("A", 0, "MON", 0), _a("B", 0, "MON", 3, "R1")])

    assert [p.message for p in report.penalties] == [
        "group 'G' has a gap on MON period 1",
        "group 'G' has a gap on MON period 2",
    ]


def test_double_session_avoid_counts_each_period() -> None:
    instance = tiny(
        lessons=[("A", "G", "T", 1, 2)],
        teachers={"T": {"avoid": slots(("MON", 0), ("MON", 1))}},
        weights=only(teacher_avoid=3),
    )

    report = score(instance, [_a("A", 0, "MON", 0)])

    assert report.criteria[0].count == 2
    assert report.total == 6


def test_late_slot_and_saturday_are_counted() -> None:
    # Grid: one block of 3 periods. A (double) ends the day on SAT, B is on MON period 2.
    instance = tiny(
        lessons=[("A", "G", "T", 1, 2), ("B", "G2", "T2", 1)],
        days=("MON", "SAT"),
        weights=only(late_slot=5, saturday=3),
    )

    report = score(instance, [_a("A", 0, "SAT", 1), _a("B", 0, "MON", 2, "R1")])

    counts = {c.criterion: c.count for c in report.criteria}
    assert counts == {Criterion.LATE_SLOT: 2, Criterion.SATURDAY: 2}
    assert report.total == 2 * 5 + 2 * 3
    assert [p.message for p in report.penalties] == [
        "A#0 is held in the last period of SAT",
        "B#0 is held in the last period of MON",
        "A#0 is held on Saturday period 1",
        "A#0 is held on Saturday period 2",
    ]
    late = report.penalties[0]
    assert (late.lesson_id, late.day, late.period, late.sessions) == (
        "A",
        Day.SAT,
        2,
        (_ref("A", 0),),
    )


def test_non_adjacent_week_days_are_not_consecutive() -> None:
    instance = tiny(
        lessons=[("A", "G", "T", 2)],
        days=("MON", "WED", "SAT", "SUN"),
        weights=only(lesson_spread=1),
    )

    assert score(instance, [_a("A", 0, "MON", 0), _a("A", 1, "WED", 0)]).total == 0
    assert score(instance, [_a("A", 0, "SAT", 0), _a("A", 1, "SUN", 0)]).total == 1


def test_zero_weight_criteria_are_absent(mini_instance: Instance) -> None:
    instance = mini_instance.model_copy(update={"weights": only(teacher_gap=1)})

    report = score(instance, VALID)

    assert [c.criterion for c in report.criteria] == [Criterion.TEACHER_GAP]
    assert {p.criterion for p in report.penalties} == {Criterion.TEACHER_GAP}
    assert report.total == 4


def test_score_module_does_not_import_ortools() -> None:
    code = "import sys, solver.score; assert 'ortools' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)
