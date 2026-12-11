"""Independent quality score of a timetable (soft criteria).

Recomputes every penalty from the raw instance data, like ``verify()``: it shares no code
with the CP-SAT side (no OR-Tools, no ``solver.domain``, no ``solver.soft``). When the solver
reports OPTIMAL, its objective value must equal ``score(...).total``.

Precondition: the timetable is valid (``verify()`` returns no violation). Assignments
referring to unknown lessons are ignored.
"""

from collections import defaultdict
from collections.abc import Iterable
from itertools import pairwise

from solver.models import Day, Instance, TimeSlot
from solver.result import Assignment, Criterion, CriterionScore, Penalty, ScoreReport

_WEEK = list(Day)


def score(instance: Instance, assignments: Iterable[Assignment]) -> ScoreReport:
    weights = {
        Criterion.GROUP_GAP: instance.weights.group_gap,
        Criterion.TEACHER_GAP: instance.weights.teacher_gap,
        Criterion.TEACHER_DAY: instance.weights.teacher_day,
        Criterion.TEACHER_AVOID: instance.weights.teacher_avoid,
        Criterion.LESSON_SPREAD: instance.weights.lesson_spread,
    }
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    teachers = {t.id: t for t in instance.teachers}
    lesson_order = {lesson.id: i for i, lesson in enumerate(instance.lessons)}

    placed = sorted(
        (a for a in assignments if a.lesson_id in lessons),
        key=lambda a: (lesson_order[a.lesson_id], a.session_index),
    )

    # (kind, resource id) -> day -> occupied periods
    busy: defaultdict[tuple[str, str], defaultdict[Day, set[int]]] = defaultdict(
        lambda: defaultdict(set)
    )
    lesson_days: defaultdict[str, set[Day]] = defaultdict(set)
    found: dict[Criterion, list[str]] = {c: [] for c in Criterion}

    for a in placed:
        lesson = lessons[a.lesson_id]
        teacher = teachers[lesson.teacher_id]
        periods = range(a.start_period, a.start_period + lesson.duration)
        busy[("teacher", lesson.teacher_id)][a.day].update(periods)
        busy[("group", lesson.group_id)][a.day].update(periods)
        lesson_days[a.lesson_id].add(a.day)
        for p in periods:
            if TimeSlot(day=a.day, period=p) in teacher.avoid:
                found[Criterion.TEACHER_AVOID].append(
                    f"teacher '{teacher.id}' teaches {a.lesson_id}#{a.session_index} "
                    f"on avoided slot {a.day} period {p}"
                )

    for kind, criterion, resources in (
        ("group", Criterion.GROUP_GAP, [g.id for g in instance.groups]),
        ("teacher", Criterion.TEACHER_GAP, [t.id for t in instance.teachers]),
    ):
        for res_id in resources:
            for day in _WEEK:
                occupied = busy[(kind, res_id)].get(day)
                if not occupied:
                    continue
                for p in range(min(occupied), max(occupied)):
                    if p not in occupied:
                        found[criterion].append(f"{kind} '{res_id}' has a gap on {day} period {p}")

    for teacher in instance.teachers:
        for day in _WEEK:
            if busy[("teacher", teacher.id)].get(day):
                found[Criterion.TEACHER_DAY].append(f"teacher '{teacher.id}' comes on {day}")

    for lesson in instance.lessons:
        days = lesson_days.get(lesson.id, set())
        for first, second in pairwise(_WEEK):
            if first in days and second in days:
                found[Criterion.LESSON_SPREAD].append(
                    f"lesson '{lesson.id}' has sessions on consecutive days {first} and {second}"
                )

    criteria: list[CriterionScore] = []
    penalties: list[Penalty] = []
    for criterion in Criterion:
        weight = weights[criterion]
        if weight == 0:
            continue
        messages = found[criterion]
        criteria.append(
            CriterionScore(
                criterion=criterion,
                weight=weight,
                count=len(messages),
                penalty=weight * len(messages),
            )
        )
        penalties.extend(Penalty(criterion=criterion, message=m) for m in messages)

    return ScoreReport(
        total=sum(c.penalty for c in criteria),
        criteria=tuple(criteria),
        penalties=tuple(penalties),
    )
