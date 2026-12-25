"""Calendar feed (iCalendar, RFC 5545) of a group's published timetable.

One ``VEVENT`` per dated session, no ``RRULE``: a fortnightly rule (``INTERVAL=2``) cannot
skip a holiday week, the A/B cycle counts teaching weeks only (see ``calendar``). The UID
of an event is stable (term, lesson, session, teaching week): a new publication updates the
same events in the subscribed calendars. Written by hand: no dependency. Pure.
"""

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from app.public.calendar import TermCalendar, occurrences
from solver.models import Instance
from solver.result import Assignment

TIMEZONE = "Africa/Tunis"
# Tunisia: UTC+1 all year (no daylight saving time since 2009).
_VTIMEZONE = (
    "BEGIN:VTIMEZONE",
    f"TZID:{TIMEZONE}",
    "BEGIN:STANDARD",
    "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "END:STANDARD",
    "END:VTIMEZONE",
)


@dataclass(frozen=True)
class Event:
    uid: str
    starts: datetime  # local, naive
    ends: datetime
    summary: str
    location: str
    description: str
    sequence: int = 0


def escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold(line: str) -> list[str]:
    """Lines of at most 75 octets, continued by one space; never inside a UTF-8 character."""
    out: list[str] = []
    current, size, limit = "", 0, 75
    for char in line:
        width = len(char.encode())
        if size + width > limit:
            out.append(current)
            current, size, limit = " ", 1, 75
        current += char
        size += width
    out.append(current)
    return out


def _local(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%S")


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def feed(name: str, events: Iterable[Event], stamp: datetime) -> str:
    """The whole calendar; ``stamp`` (aware): when it was published."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//EDT-Optim//Emploi du temps//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(name)}",
        f"X-WR-TIMEZONE:{TIMEZONE}",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
        *_VTIMEZONE,
    ]
    for event in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event.uid}",
            f"DTSTAMP:{_utc(stamp)}",
            f"SEQUENCE:{event.sequence}",
            f"DTSTART;TZID={TIMEZONE}:{_local(event.starts)}",
            f"DTEND;TZID={TIMEZONE}:{_local(event.ends)}",
            f"SUMMARY:{escape(event.summary)}",
            f"LOCATION:{escape(event.location)}",
            f"DESCRIPTION:{escape(event.description)}",
            "TRANSP:OPAQUE",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "".join(f"{part}\r\n" for line in lines for part in fold(line))


def uid(term_key: str, lesson_id: str, session_index: int, teaching_week: int) -> str:
    digest = hashlib.sha256(
        f"{term_key}|{lesson_id}|{session_index}|{teaching_week}".encode()
    ).hexdigest()
    return f"{digest[:32]}@edt-optim"


def term_events(
    term_key: str,
    calendar: TermCalendar,
    instance: Instance,
    assignments: Sequence[Assignment],
    lesson_ids: set[str],
    sequence: int = 0,
) -> list[Event]:
    """The events of the given lessons over a term."""
    lessons = {x.id: x for x in instance.lessons}
    subjects = {x.id: x.name for x in instance.subjects}
    teachers = {x.id: x.name for x in instance.teachers}
    rooms = {x.id: x.name for x in instance.rooms}
    audiences = (
        {x.id: x.name for x in instance.sections}
        | {x.id: x.name for x in instance.groups}
        | {x.id: x.name for x in instance.subgroups}
    )
    room_of = {(a.lesson_id, a.session_index): a.room_id for a in assignments}
    events: list[Event] = []
    for o in occurrences(calendar, instance, assignments, lesson_ids):
        lesson = lessons[o.lesson_id]
        audience = audiences.get(lesson.audience.id, lesson.audience.id)
        events.append(
            Event(
                uid=uid(term_key, o.lesson_id, o.session_index, o.teaching_week),
                starts=o.starts,
                ends=o.ends,
                summary=f"{subjects[lesson.subject_id]} ({lesson.kind})",
                location=rooms.get(room_of[(o.lesson_id, o.session_index)], ""),
                description=f"{teachers[lesson.teacher_id]} · {audience}",
                sequence=sequence,
            )
        )
    return events
