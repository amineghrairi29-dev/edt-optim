"""Independent quality score of a timetable (soft criteria).

Recomputes every penalty from the raw instance data, like ``verify()``: it shares no code
with the CP-SAT side (no OR-Tools, no ``solver.domain``, no ``solver.soft``, no audience
resolution of ``solver.models``); it reuses the audience expansion of ``verify``. When the
solver reports OPTIMAL, its objective value must equal ``score(...).total``.

Student gaps are counted per atom (a subgroup, or a group without subgroups): what one
student actually lives, lectures, tutorials and practicals together.

Weeks: every criterion is counted in each week of the cycle (``verify.cycle_of``) and the
counts are added up: ``total`` covers week A + week B once there are fortnightly sessions,
like the solver's objective. A penalty found in both weeks is listed once with ``week``
None and counts twice; one found in a single week carries that week.

Precondition: the timetable is valid (``verify()`` returns no violation). Assignments
referring to unknown lessons are ignored.
"""

from collections import defaultdict
from collections.abc import Iterable
from itertools import pairwise
from typing import NamedTuple

from solver.models import Day, Instance, TimeSlot, Week
from solver.result import (
    Assignment,
    Criterion,
    CriterionScore,
    Penalty,
    ScoreReport,
    SessionRef,
)
from solver.verify import cycle_of, reach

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
        Criterion.LATE_SLOT: instance.weights.late_slot,
        Criterion.SATURDAY: instance.weights.saturday,
    }
    last_period = len(instance.grid.periods) - 1
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    teachers = {t.id: t for t in instance.teachers}
    lesson_order = {lesson.id: i for i, lesson in enumerate(instance.lessons)}
    reaches = reach(instance)
    parent = {sub.id: sub.group_id for sub in instance.subgroups}
    split = set(parent.values())
    atoms = [
        atom
        for group in instance.groups
        for atom in (
            [("subgroup", s.id) for s in instance.subgroups if s.group_id == group.id]
            if group.id in split
            else [("group", group.id)]
        )
    ]

    placed = sorted(
        (a for a in assignments if a.lesson_id in lessons),
        key=lambda a: (lesson_order[a.lesson_id], a.session_index),
    )

    def penalties_of(week: Week) -> dict[Criterion, list[Penalty]]:
        """Penalties of one week of the cycle: its weekly and fortnightly sessions."""
        in_week = [a for a in placed if a.week is None or a.week == week]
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

        for a in in_week:
            lesson = lessons[a.lesson_id]
            teacher = teachers[lesson.teacher_id]
            ref = SessionRef(lesson_id=a.lesson_id, session_index=a.session_index)
            periods = range(a.start_period, a.start_period + lesson.duration)
            for key in (("teacher", lesson.teacher_id), *reaches[a.lesson_id].atoms):
                busy[key][a.day].update(periods)
                held[key][a.day].append(_Held(a.start_period, periods.stop, ref))
            lesson_sessions[a.lesson_id][a.day].append(ref)
            if last_period in periods:
                found[Criterion.LATE_SLOT].append(
                    Penalty(
                        criterion=Criterion.LATE_SLOT,
                        message=f"{a.lesson_id}#{a.session_index} is held in the last period "
                        f"of {a.day}",
                        lesson_id=a.lesson_id,
                        day=a.day,
                        period=last_period,
                        sessions=(ref,),
                    )
                )
            if a.day == Day.SAT:
                found[Criterion.SATURDAY].extend(
                    Penalty(
                        criterion=Criterion.SATURDAY,
                        message=f"{a.lesson_id}#{a.session_index} is held on Saturday period {p}",
                        lesson_id=a.lesson_id,
                        day=a.day,
                        period=p,
                        sessions=(ref,),
                    )
                    for p in periods
                )
            for p in periods:
                if TimeSlot(day=a.day, period=p) in teacher.avoid:
                    found[Criterion.TEACHER_AVOID].append(
                        Penalty(
                            criterion=Criterion.TEACHER_AVOID,
                            message=f"teacher '{teacher.id}' teaches "
                            f"{a.lesson_id}#{a.session_index} on avoided slot {a.day} period {p}",
                            teacher_id=teacher.id,
                            day=a.day,
                            period=p,
                            sessions=(ref,),
                        )
                    )

        for criterion, resources in (
            (Criterion.GROUP_GAP, atoms),
            (Criterion.TEACHER_GAP, [("teacher", t.id) for t in instance.teachers]),
        ):
            for kind, res_id in resources:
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
                                group_id=(
                                    res_id
                                    if kind == "group"
                                    else parent[res_id]
                                    if kind == "subgroup"
                                    else None
                                ),
                                subgroup_id=res_id if kind == "subgroup" else None,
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
        return found

    cycle = cycle_of(instance)
    by_week = [penalties_of(week) for week in cycle]

    criteria: list[CriterionScore] = []
    penalties: list[Penalty] = []
    for criterion in Criterion:
        weight = weights[criterion]
        if weight == 0:
            continue
        if len(by_week) == 1:
            items = by_week[0][criterion]
            criteria.append(
                CriterionScore(
                    criterion=criterion,
                    weight=weight,
                    count=len(items),
                    penalty=weight * len(items),
                )
            )
            penalties.extend(items)
            continue
        in_a, in_b = by_week[0][criterion], by_week[1][criterion]
        count = len(in_a) + len(in_b)
        criteria.append(
            CriterionScore(
                criterion=criterion,
                weight=weight,
                count=count,
                penalty=weight * count,
                count_a=len(in_a),
                count_b=len(in_b),
            )
        )
        set_a, set_b = set(in_a), set(in_b)
        penalties.extend(p if p in set_b else _in_week(p, Week.A) for p in in_a)
        penalties.extend(_in_week(p, Week.B) for p in in_b if p not in set_a)

    return ScoreReport(
        total=sum(c.penalty for c in criteria),
        criteria=tuple(criteria),
        penalties=tuple(penalties),
        weeks=len(cycle),
    )


def _in_week(penalty: Penalty, week: Week) -> Penalty:
    return penalty.model_copy(update={"week": week, "message": f"{penalty.message} in week {week}"})
