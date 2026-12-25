"""Calendar of a term: teaching weeks, holidays, the A/B cycle and dated sessions.

The A/B cycle counts **teaching weeks**, not calendar weeks: the week of ``starts_on`` is
week A, the next teaching week B, and a holiday week does not count. Counting calendar
weeks would swap A and B for the rest of the term after an odd number of holiday weeks.

The public page ("this week", "next week", "holidays") and the calendar feed both use this
module, so they never disagree. Pure: no FastAPI, no database.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum

from solver.models import Day, Instance, Week
from solver.result import Assignment

_OFFSET = {day: i for i, day in enumerate(Day)}


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class TermCalendar:
    """``holiday_weeks``: any day of each week without classes (kept as its Monday)."""

    starts_on: date
    ends_on: date
    holiday_weeks: frozenset[date] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.ends_on <= self.starts_on:
            raise ValueError("a term ends after it starts")
        object.__setattr__(
            self, "holiday_weeks", frozenset(monday_of(d) for d in self.holiday_weeks)
        )


@dataclass(frozen=True)
class TeachingWeek:
    number: int  # 1 for the first teaching week
    monday: date
    week: Week


def teaching_weeks(calendar: TermCalendar) -> list[TeachingWeek]:
    out: list[TeachingWeek] = []
    monday = monday_of(calendar.starts_on)
    while monday <= calendar.ends_on:
        if monday not in calendar.holiday_weeks:
            number = len(out) + 1
            out.append(TeachingWeek(number, monday, Week.A if number % 2 else Week.B))
        monday += timedelta(weeks=1)
    return out


class Phase(StrEnum):
    BEFORE = "before"
    TEACHING = "teaching"
    HOLIDAY = "holiday"
    AFTER = "after"


@dataclass(frozen=True)
class WeekState:
    """Where a day falls: ``current`` is its teaching week (``TEACHING`` only); ``next`` the
    first teaching week after it (the next one, or the one classes resume)."""

    phase: Phase
    monday: date
    current: TeachingWeek | None
    next: TeachingWeek | None


def week_state(calendar: TermCalendar, day: date) -> WeekState:
    monday = monday_of(day)
    weeks = teaching_weeks(calendar)
    current = next((w for w in weeks if w.monday == monday), None)
    following = next((w for w in weeks if w.monday > monday), None)
    if day < calendar.starts_on:
        phase = Phase.BEFORE
        following = weeks[0] if weeks else None
    elif day > calendar.ends_on:
        phase, current, following = Phase.AFTER, None, None
    elif current is None:
        phase = Phase.HOLIDAY
    else:
        phase = Phase.TEACHING
    if phase is not Phase.TEACHING:
        current = None
    return WeekState(phase, monday, current, following)


@dataclass(frozen=True)
class Occurrence:
    """One dated session. Times are local (Africa/Tunis), naive."""

    lesson_id: str
    session_index: int
    teaching_week: int
    week: Week
    starts: datetime
    ends: datetime


def occurrences(
    calendar: TermCalendar,
    instance: Instance,
    assignments: Iterable[Assignment],
    lesson_ids: Sequence[str] | set[str] | None = None,
) -> list[Occurrence]:
    """Every dated session of the term (of ``lesson_ids`` only, when given), in time order.
    A fortnightly session is held in the teaching weeks of its letter only."""
    lessons = {x.id: x for x in instance.lessons}
    periods = instance.grid.periods
    chosen = [
        a
        for a in assignments
        if a.lesson_id in lessons and (lesson_ids is None or a.lesson_id in lesson_ids)
    ]
    out: list[Occurrence] = []
    for week in teaching_weeks(calendar):
        for a in chosen:
            if a.week is not None and a.week is not week.week:
                continue
            day = week.monday + timedelta(days=_OFFSET[a.day])
            if not calendar.starts_on <= day <= calendar.ends_on:
                continue
            last = a.start_period + lessons[a.lesson_id].duration - 1
            out.append(
                Occurrence(
                    lesson_id=a.lesson_id,
                    session_index=a.session_index,
                    teaching_week=week.number,
                    week=week.week,
                    starts=datetime.combine(day, periods[a.start_period].start),
                    ends=datetime.combine(day, periods[last].end),
                )
            )
    return sorted(out, key=lambda o: (o.starts, o.lesson_id, o.session_index))
