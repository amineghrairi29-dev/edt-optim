"""Calendar of a term (app.public.calendar) and its feed (app.public.ics): pure."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest

from app.public.calendar import (
    Phase,
    TermCalendar,
    occurrences,
    teaching_weeks,
    week_state,
)
from app.public.ics import escape, feed, fold, term_events, uid
from solver.models import Day, Instance, Week
from solver.result import Assignment

# Monday 14 September 2026, twelve calendar weeks.
START = date(2026, 9, 14)
END = date(2026, 12, 4)


def monday(n: int) -> date:
    """Monday of calendar week n (1: the week of START)."""
    return START + timedelta(weeks=n - 1)


def instance() -> Instance:
    data: dict[str, Any] = {
        "grid": {
            "days": ["MON", "TUE", "WED"],
            "periods": [
                {"start": "08:30", "end": "10:00", "starts_block": True},
                {"start": "10:15", "end": "11:45"},
            ],
        },
        "teachers": [{"id": "T1", "name": "Enseignant, Maths"}],
        "sections": [{"id": "S", "name": "S"}],
        "groups": [{"id": "G1", "name": "Groupe 1", "section_id": "S", "size": 20}],
        "rooms": [{"id": "R1", "name": "Salle 1", "capacity": 30}],
        "subjects": [{"id": "M", "name": "Mathématiques"}],
        "lessons": [
            {"id": "W", "group_id": "G1", "subject_id": "M", "teacher_id": "T1",
             "sessions_per_week": 1, "duration": 2},
            {"id": "QA", "group_id": "G1", "subject_id": "M", "teacher_id": "T1",
             "sessions_per_week": 0, "fortnightly_sessions": 1},
            {"id": "QB", "group_id": "G1", "subject_id": "M", "teacher_id": "T1",
             "sessions_per_week": 0, "fortnightly_sessions": 1},
        ],
    }  # fmt: skip
    return Instance.model_validate(data)


SESSIONS = [
    Assignment(lesson_id="W", session_index=0, day=Day.MON, start_period=0, room_id="R1"),
    Assignment(
        lesson_id="QA", session_index=0, day=Day.TUE, start_period=0, room_id="R1", week=Week.A
    ),
    Assignment(
        lesson_id="QB", session_index=0, day=Day.WED, start_period=1, room_id="R1", week=Week.B
    ),
]


def letters(calendar: TermCalendar) -> dict[date, Week]:
    return {w.monday: w.week for w in teaching_weeks(calendar)}


def test_without_holidays_weeks_alternate_from_the_start() -> None:
    weeks = teaching_weeks(TermCalendar(START, END))
    assert len(weeks) == 12
    assert [w.week for w in weeks[:4]] == [Week.A, Week.B, Week.A, Week.B]
    assert weeks[0].monday == START and weeks[0].number == 1


@pytest.mark.parametrize("length", [1, 2])
def test_holidays_do_not_count_in_the_cycle(length: int) -> None:
    # Teaching weeks 1-5 (A B A B A), holidays from calendar week 6, then B, A, B...
    holidays = frozenset(monday(6 + i) for i in range(length))
    calendar = TermCalendar(START, END, holidays)
    by_monday = letters(calendar)
    assert [by_monday[monday(n)] for n in range(1, 6)] == [Week.A, Week.B, Week.A, Week.B, Week.A]
    assert all(h not in by_monday for h in holidays)
    after = [by_monday[monday(n)] for n in range(6 + length, 13)]
    assert after == [Week.B, Week.A, Week.B, Week.A, Week.B, Week.A, Week.B][: len(after)]
    assert len(by_monday) == 12 - length


def test_any_day_names_its_holiday_week() -> None:
    calendar = TermCalendar(START, END, frozenset({monday(6) + timedelta(days=3)}))
    assert monday(6) in calendar.holiday_weeks
    assert monday(6) not in letters(calendar)


@pytest.mark.parametrize("length", [1, 2])
def test_no_session_during_holidays_and_the_right_letters_after(length: int) -> None:
    holidays = frozenset(monday(6 + i) for i in range(length))
    calendar = TermCalendar(START, END, holidays)
    dated = occurrences(calendar, instance(), SESSIONS)
    for o in dated:
        assert o.starts.date() - timedelta(days=o.starts.weekday()) not in holidays
    by_monday = letters(calendar)
    for o in dated:
        week = by_monday[o.starts.date() - timedelta(days=o.starts.weekday())]
        assert o.week is week
        if o.lesson_id == "QA":
            assert week is Week.A
        if o.lesson_id == "QB":
            assert week is Week.B
    teaching = 12 - length
    assert sum(o.lesson_id == "W" for o in dated) == teaching
    assert sum(o.lesson_id == "QA" for o in dated) == (teaching + 1) // 2
    assert sum(o.lesson_id == "QB" for o in dated) == teaching // 2


def test_occurrences_have_their_times_and_stay_inside_the_term() -> None:
    # Starts on a Tuesday, ends on a Tuesday: no Monday session in the first week, none
    # after the end.
    calendar = TermCalendar(START + timedelta(days=1), monday(3) + timedelta(days=1))
    dated = occurrences(calendar, instance(), SESSIONS, {"W"})
    assert [o.starts for o in dated] == [
        datetime.combine(monday(2), time(8, 30)),
        datetime.combine(monday(3), time(8, 30)),
    ]
    assert dated[0].ends == datetime.combine(monday(2), time(11, 45))  # two periods


def test_the_week_of_a_day() -> None:
    calendar = TermCalendar(START, END, frozenset({monday(6), monday(7)}))
    before = week_state(calendar, START - timedelta(days=3))
    assert before.phase is Phase.BEFORE and before.next is not None
    assert before.next.monday == START

    teaching = week_state(calendar, monday(5) + timedelta(days=2))
    assert teaching.phase is Phase.TEACHING
    assert teaching.current is not None and teaching.current.week is Week.A
    assert teaching.next is not None and teaching.next.monday == monday(8)
    assert teaching.next.week is Week.B

    holiday = week_state(calendar, monday(6) + timedelta(days=4))
    assert holiday.phase is Phase.HOLIDAY and holiday.current is None
    assert holiday.next is not None and holiday.next.monday == monday(8)

    after = week_state(calendar, END + timedelta(days=1))
    assert after.phase is Phase.AFTER and after.next is None


def test_a_term_ends_after_it_starts() -> None:
    with pytest.raises(ValueError):
        TermCalendar(START, START)


def test_lines_are_folded_at_75_octets_without_cutting_a_character() -> None:
    line = "SUMMARY:" + "é" * 80
    parts = fold(line)
    assert all(len(p.encode()) <= 75 for p in parts)
    assert all(p.startswith(" ") for p in parts[1:])
    assert "".join(p[1:] if i else p for i, p in enumerate(parts)) == line


def test_text_is_escaped() -> None:
    assert escape("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"


def test_the_feed() -> None:
    calendar = TermCalendar(START, END, frozenset({monday(6)}))
    events = term_events("term-1", calendar, instance(), SESSIONS, {"W", "QA"}, sequence=2)
    text = feed("Groupe 1", events, datetime(2026, 9, 1, 9, 0, tzinfo=UTC))
    assert text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "\n" not in text.replace("\r\n", "")
    assert text.count("BEGIN:VEVENT") == 11 + 6  # W every teaching week, QA in A weeks
    assert "RRULE" not in text
    assert "DTSTART;TZID=Africa/Tunis:20260914T083000" in text
    assert "DTEND;TZID=Africa/Tunis:20260914T114500" in text
    assert "DTSTAMP:20260901T090000Z" in text
    assert "SUMMARY:Mathématiques (TD)" in text
    assert "LOCATION:Salle 1" in text
    assert "DESCRIPTION:Enseignant\\, Maths · Groupe 1" in text
    assert "SEQUENCE:2" in text
    assert "TZOFFSETTO:+0100" in text


def test_uids_are_stable_and_distinct() -> None:
    calendar = TermCalendar(START, END)
    first = term_events("term-1", calendar, instance(), SESSIONS, {"W", "QA", "QB"})
    again = term_events("term-1", calendar, instance(), SESSIONS, {"W", "QA", "QB"})
    assert [e.uid for e in first] == [e.uid for e in again]
    assert len({e.uid for e in first}) == len(first)
    assert uid("term-1", "W", 0, 1) != uid("term-2", "W", 0, 1)


def test_a_holiday_keeps_the_uids_of_the_weeks_before() -> None:
    plain = term_events("t", TermCalendar(START, END), instance(), SESSIONS, {"W"})
    with_holiday = term_events(
        "t", TermCalendar(START, END, frozenset({monday(6)})), instance(), SESSIONS, {"W"}
    )
    assert [e.uid for e in with_holiday[:5]] == [e.uid for e in plain[:5]]
