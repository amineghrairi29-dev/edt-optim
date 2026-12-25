"""Indicators of a timetable, per week: the diagnosis of phase B, the scenario comparisons
and the dashboard (phase D). Pure: an Instance and its sessions in, numbers out.

Per week: the mean of weeks A and B when there are fortnightly sessions. A student is an
atom: a subgroup, or a group without subgroups. A gap is a free period between two sessions
of the same day. "Late" is the last period of the day.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from solver.models import Day, Instance, Week
from solver.result import Assignment
from solver.score import score
from solver.verify import reach

AFTERNOON = 3  # first period after the lunch break (grid of the studied school)


@dataclass(frozen=True)
class Metrics:
    """One timetable, per week."""

    score: float
    score_base: float  # without the late-slot and Saturday criteria (comparable with before)
    group_gap: float  # score criteria, counts
    teacher_gap: float
    teacher_day: float
    lesson_spread: float
    late_slot: float
    saturday_periods: float  # the SATURDAY criterion
    student_gaps: float  # mean gaps of a student (atom)
    student_gaps_max: float
    students_with_gaps: float  # share of students with at least one gap
    student_days: float  # mean days of presence of a student
    teacher_days: float  # mean days of presence of a teacher
    teacher_gaps: float  # mean gaps of a teacher
    room_occupancy: float  # share of room periods used
    rooms_used: float
    session_periods: float  # periods of sessions held
    late: float  # periods of sessions held in the last period of the day
    saturday: float  # periods of sessions held on Saturday
    saturday_afternoon: float


def metrics(instance: Instance, assignments: Sequence[Assignment]) -> Metrics:
    report = score(instance, assignments)
    weeks = weeks_of(instance)
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    reaches = reach(instance)
    atoms = {atom for r in reaches.values() for atom in r.atoms}
    teachers = {lesson.teacher_id for lesson in instance.lessons}
    late = len(instance.grid.periods) - 1

    totals: defaultdict[str, float] = defaultdict(float)
    gaps_per_atom: defaultdict[tuple[str, str], float] = defaultdict(float)
    rooms_used: set[str] = set()
    for week in weeks:
        busy: defaultdict[tuple[str, str], defaultdict[Day, set[int]]] = defaultdict(
            lambda: defaultdict(set)
        )
        rooms: set[tuple[str, Day, int]] = set()
        for a in assignments:
            if a.week not in (None, week):
                continue
            lesson = lessons[a.lesson_id]
            periods = range(a.start_period, a.start_period + lesson.duration)
            for key in (("teacher", lesson.teacher_id), *reaches[a.lesson_id].atoms):
                busy[key][a.day].update(periods)
            rooms.update((a.room_id, a.day, p) for p in periods)
            rooms_used.add(a.room_id)
            totals["session_periods"] += len(periods)
            totals["late"] += late in periods
            totals["saturday"] += len(periods) * (a.day == Day.SAT)
            totals["saturday_afternoon"] += sum(p >= AFTERNOON for p in periods) * (
                a.day == Day.SAT
            )
        for atom in atoms:
            atom_gaps = gaps(busy[atom])
            gaps_per_atom[atom] += atom_gaps
            totals["student_days"] += len(busy[atom])
        for teacher in teachers:
            totals["teacher_days"] += len(busy[("teacher", teacher)])
            totals["teacher_gaps"] += gaps(busy[("teacher", teacher)])
        totals["room_periods"] += len(rooms)

    n = len(weeks)
    count = {c.criterion.value: c.count / n for c in report.criteria}
    added = sum(c.penalty for c in report.criteria if c.criterion.value in _ADDED)
    capacity = len(instance.rooms) * len(instance.grid.days) * len(instance.grid.periods)
    return Metrics(
        score=report.total / report.weeks,
        score_base=(report.total - added) / report.weeks,
        group_gap=count.get("GROUP_GAP", 0),
        teacher_gap=count.get("TEACHER_GAP", 0),
        teacher_day=count.get("TEACHER_DAY", 0),
        lesson_spread=count.get("LESSON_SPREAD", 0),
        late_slot=count.get("LATE_SLOT", 0),
        saturday_periods=count.get("SATURDAY", 0),
        student_gaps=sum(gaps_per_atom.values()) / n / max(len(atoms), 1),
        student_gaps_max=max(gaps_per_atom.values(), default=0) / n,
        students_with_gaps=sum(g > 0 for g in gaps_per_atom.values()) / max(len(atoms), 1),
        student_days=totals["student_days"] / n / max(len(atoms), 1),
        teacher_days=totals["teacher_days"] / n / max(len(teachers), 1),
        teacher_gaps=totals["teacher_gaps"] / n / max(len(teachers), 1),
        room_occupancy=totals["room_periods"] / n / capacity,
        rooms_used=len(rooms_used),
        session_periods=totals["session_periods"] / n,
        late=totals["late"] / n,
        saturday=totals["saturday"] / n,
        saturday_afternoon=totals["saturday_afternoon"] / n,
    )


_ADDED = ("LATE_SLOT", "SATURDAY")  # criteria added in phase B


def weeks_of(instance: Instance) -> tuple[Week | None, ...]:
    return (Week.A, Week.B) if any(x.fortnightly_sessions for x in instance.lessons) else (None,)


def gaps(days: dict[Day, set[int]]) -> int:
    return sum(max(p) - min(p) + 1 - len(p) for p in days.values() if p)


@dataclass(frozen=True)
class SlotUse:
    """Rooms used in one slot of the grid (per week), against the rooms open then."""

    day: Day
    period: int
    used: float
    open: int


def room_use(instance: Instance, assignments: Iterable[Assignment]) -> list[SlotUse]:
    weeks = weeks_of(instance)
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    used: defaultdict[tuple[Day, int], set[tuple[Week | None, str]]] = defaultdict(set)
    for a in assignments:
        duration = lessons[a.lesson_id].duration
        for week in weeks:
            if a.week in (None, week):
                for p in range(a.start_period, a.start_period + duration):
                    used[(a.day, p)].add((week, a.room_id))
    grid = instance.grid
    return [
        SlotUse(
            day=day,
            period=period,
            used=len(used[(day, period)]) / len(weeks),
            open=0
            if any(s.day == day and s.period == period for s in grid.closed)
            else sum(
                not any(s.day == day and s.period == period for s in r.unavailable)
                for r in instance.rooms
            ),
        )
        for day in grid.days
        for period in range(len(grid.periods))
    ]


@dataclass(frozen=True)
class TeacherLoad:
    """A teacher's week: periods taught, days of presence, gaps."""

    teacher_id: str
    name: str
    periods: float
    days: float
    gaps: float


def teacher_loads(instance: Instance, assignments: Iterable[Assignment]) -> list[TeacherLoad]:
    weeks = weeks_of(instance)
    lessons = {lesson.id: lesson for lesson in instance.lessons}
    busy: defaultdict[tuple[str, Week | None], defaultdict[Day, set[int]]] = defaultdict(
        lambda: defaultdict(set)
    )
    for a in assignments:
        lesson = lessons[a.lesson_id]
        for week in weeks:
            if a.week in (None, week):
                periods = range(a.start_period, a.start_period + lesson.duration)
                busy[(lesson.teacher_id, week)][a.day].update(periods)
    n = len(weeks)
    return [
        TeacherLoad(
            teacher_id=t.id,
            name=t.name,
            periods=sum(len(p) for w in weeks for p in busy[(t.id, w)].values()) / n,
            days=sum(len(busy[(t.id, w)]) for w in weeks) / n,
            gaps=sum(gaps(busy[(t.id, w)]) for w in weeks) / n,
        )
        for t in instance.teachers
    ]


class Verdict(StrEnum):
    BETTER = "better"
    WORSE = "worse"
    NOT_SIGNIFICANT = "not_significant"  # within the noise of two identical runs
    NEUTRAL = "neutral"  # no better side (room occupancy)


# Indicators compared, and whether less is better (None: neither).
INDICATORS: tuple[tuple[str, bool | None], ...] = (
    ("score", True),
    ("student_gaps", True),
    ("teacher_gaps", True),
    ("teacher_days", True),
    ("student_days", True),
    ("late", True),
    ("saturday", True),
    ("room_occupancy", None),
)


@dataclass(frozen=True)
class Delta:
    indicator: str
    control: float
    scenario: float
    relative: float  # (scenario - control) / max(|control|, 1)
    verdict: Verdict


def compare(control: Metrics, scenario: Metrics, threshold: float) -> list[Delta]:
    """Scenario against its control (same base, same duration). A relative difference below
    ``threshold`` (two identical runs differ by 2 to 3 %) is not significant. The scale is
    the control value, at least 1, so that a count going from 0 to 2 still counts."""
    deltas = []
    for name, less_is_better in INDICATORS:
        c, s = float(getattr(control, name)), float(getattr(scenario, name))
        relative = (s - c) / max(abs(c), 1.0)
        if less_is_better is None:
            verdict = Verdict.NEUTRAL
        elif abs(relative) < threshold:
            verdict = Verdict.NOT_SIGNIFICANT
        else:
            verdict = Verdict.BETTER if (relative < 0) == less_is_better else Verdict.WORSE
        deltas.append(Delta(name, c, s, relative, verdict))
    return deltas
