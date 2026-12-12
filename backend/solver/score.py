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
from typing import NamedTuple

from solver.models import Day, Instance, TimeSlot
from solver.result import (
    Assignment,
    Criterion,
    CriterionScore,
    Penalty,
    ScoreReport,
    SessionRef,
)

_WEEK = list(Day)


class _Held(NamedTuple):
    """A session held by a teacher or a group: periods ``start`` to ``end`` (excluded)."""

    start: int
    end: int
    ref: SessionRef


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

    # (kind, resource id) -> day -> occupied periods, and the sessions there
    busy: defaultdict[tuple[str, str], defaultdict[Day, set[int]]] = defaultdict(
        lambda: defaultdict(set)
    )
    held: defaultdict[tuple[str, str], defaultdict[Day, list[_Held]]] = defaultdict(
        lambda: defaultdict(list)
    )
    lesson_sessions: defaultdict[str, defaultdict[Day, list[SessionRef]]] = defaultdict(
        lambda: defaultdict(list)
    )
    found: dict[Criterion, list[Penalty]] = {c: [] for c in Criterion}

    for a in placed:
        lesson = lessons[a.lesson_id]
        teacher = teachers[lesson.teacher_id]
        ref = SessionRef(lesson_id=a.lesson_id, session_index=a.session_index)
        periods = range(a.start_period, a.start_period + lesson.duration)
        for key in (("teacher", lesson.teacher_id), ("group", lesson.group_id)):
            busy[key][a.day].update(periods)
            held[key][a.day].append(_Held(a.start_period, periods.stop, ref))
        lesson_sessions[a.lesson_id][a.day].append(ref)
        for p in periods:
            if TimeSlot(day=a.day, period=p) in teacher.avoid:
                found[Criterion.TEACHER_AVOID].append(
                    Penalty(
                        criterion=Criterion.TEACHER_AVOID,
                        message=f"teacher '{teacher.id}' teaches {a.lesson_id}#{a.session_index} "
                        f"on avoided slot {a.day} period {p}",
                        teacher_id=teacher.id,
                        day=a.day,
                        period=p,
                        sessions=(ref,),
                    )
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
                sessions = held[(kind, res_id)][day]
                for p in range(min(occupied), max(occupied)):
                    if p in occupied:
                        continue
                    before = max((h for h in sessions if h.end <= p), key=lambda h: h.end)
                    after = min((h for h in sessions if h.start > p), key=lambda h: h.start)
                    found[criterion].append(
                        Penalty(
                            criterion=criterion,
                            message=f"{kind} '{res_id}' has a gap on {day} period {p}",
                            teacher_id=res_id if kind == "teacher" else None,
                            group_id=res_id if kind == "group" else None,
                            day=day,
                            period=p,
                            sessions=(before.ref, after.ref),
                        )
                    )

    for teacher in instance.teachers:
        for day in _WEEK:
            if busy[("teacher", teacher.id)].get(day):
                found[Criterion.TEACHER_DAY].append(
                    Penalty(
                        criterion=Criterion.TEACHER_DAY,
                        message=f"teacher '{teacher.id}' comes on {day}",
                        teacher_id=teacher.id,
                        day=day,
                        sessions=tuple(h.ref for h in held[("teacher", teacher.id)][day]),
                    )
                )

    for lesson in instance.lessons:
        by_day = lesson_sessions[lesson.id]
        for first, second in pairwise(_WEEK):
            if first in by_day and second in by_day:
                found[Criterion.LESSON_SPREAD].append(
                    Penalty(
                        criterion=Criterion.LESSON_SPREAD,
                        message=f"lesson '{lesson.id}' has sessions on consecutive days "
                        f"{first} and {second}",
                        lesson_id=lesson.id,
                        day=first,
                        sessions=(*by_day[first], *by_day[second]),
                    )
                )

    criteria: list[CriterionScore] = []
    penalties: list[Penalty] = []
    for criterion in Criterion:
        weight = weights[criterion]
        if weight == 0:
            continue
        items = found[criterion]
        criteria.append(
            CriterionScore(
                criterion=criterion,
                weight=weight,
                count=len(items),
                penalty=weight * len(items),
            )
        )
        penalties.extend(items)

    return ScoreReport(
        total=sum(c.penalty for c in criteria),
        criteria=tuple(criteria),
        penalties=tuple(penalties),
    )
