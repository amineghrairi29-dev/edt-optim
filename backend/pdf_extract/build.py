"""Raw sessions -> an ``Instance`` and the current timetable as assignments.

What the PDF gives, and what is assumed (listed in the report):

- **Grid**: Monday to Saturday, the six 1h30 periods of the published timetable, two blocks
  (morning, afternoon). A session that is not one period or two consecutive periods of a
  block is **excluded**, from the instance and from the current timetable alike: the three
  timetables compared hold exactly the same sessions.
- **One session, several pages**: a lecture shared by several groups is printed on each of
  their pages; it is read once (same day, time, subject, teacher, room, kind and Q badge).
  A fortnightly session printed alike on two groups' pages reads the same way: the PDF cannot
  tell one session of both groups from two sessions alternating, week A and week B.
- **Sections**: from the printed names: ``1 IAG 11`` to ``1 IAG 13`` form ``1 IAG 1x`` (the
  first digit of a two-digit number), ``3 Mkg 1`` and ``3 Mkg 2`` form ``3 Mkg``; a master's
  group is its own section. A session shared by part of a section, or by several sections,
  cannot be held by one audience: excluded. (Groups connected by shared sessions would give
  fewer, larger sections and exclude about three times as many sessions.)
- **Lessons**: one per audience, subject, teacher, kind, duration and room kind; the room
  kind is the one of the rooms it uses today. Sessions of a lesson on the same day (a rule
  of the solver forbids it) go to separate lessons, so that today's timetable stays valid.
- **Sizes**: not in the PDF. 30 per group, 15 per subgroup; a room's capacity is the largest
  audience it holds today (the current timetable is feasible, and the solver does not put a
  large section in a room that only held a small one).
- **Weeks of fortnightly sessions**: not printed. Week A, unless it collides with a
  fortnightly session already placed in A (the other subgroup, the other group): then B.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import time
from enum import StrEnum
from typing import NamedTuple

from pdf_extract.anonymize import Pseudonyms
from pdf_extract.extract import Extraction, RawSession, Unread
from solver.models import (
    Day,
    Group,
    Instance,
    Lesson,
    Period,
    Room,
    Section,
    SessionKind,
    Subgroup,
    Subject,
    Teacher,
    TimeGrid,
    TimeSlot,
    Week,
    Weights,
)
from solver.result import Assignment

GRID = TimeGrid(
    days=(Day.MON, Day.TUE, Day.WED, Day.THU, Day.FRI, Day.SAT),
    periods=(
        Period(start=time(8), end=time(9, 30), starts_block=True),
        Period(start=time(9, 40), end=time(11, 10)),
        Period(start=time(11, 10), end=time(12, 40)),
        Period(start=time(13, 25), end=time(14, 55), starts_block=True),
        Period(start=time(14, 55), end=time(16, 25)),
        Period(start=time(16, 30), end=time(18)),
    ),
    # Saturday afternoon: the school is closed (no session there in the published timetable).
    closed=frozenset(TimeSlot(day=Day.SAT, period=p) for p in (3, 4, 5)),
)
# The late-slot and Saturday weights are calibrated on the real data (docs/benchmarks.md):
# the smallest that keep the generated timetables at or below today's counts.
LATE_WEIGHT, SATURDAY_WEIGHT = 1, 1
WEIGHTS = Weights(late_slot=LATE_WEIGHT, saturday=SATURDAY_WEIGHT)
GROUP_SIZE = 30
SUBGROUP_SIZE = 15
ROOM_KINDS = {
    "Amphi": "amphi",
    "Salle": "standard",
    "TP": "lab_info",
    "Labo": "language_lab",
    "Bib": "library",
}


_NUMBERED = re.compile(r"^(\d [A-Za-z ]+?) (\d)(\d)?$")


class Exclusion(StrEnum):
    OFF_GRID = "off_grid"  # not one period or two consecutive periods of a block
    NO_KIND = "no_kind"  # no C / TD / TP / CI badge
    PARTIAL_SECTION = "partial_section"  # part of a section, or several sections


@dataclass(frozen=True)
class Occurrence:
    """A session of the current timetable, read once, whatever the pages it is printed on."""

    day: Day
    start: time
    end: time
    subject: str
    teacher: str  # pseudonym
    room: str  # pseudonym
    room_kind: str
    kind: SessionKind | None
    fortnightly: bool
    groups: frozenset[str]  # the pages' groups (one for a subgroup session)
    subgroup: str | None  # letter


class LessonKey(NamedTuple):
    level: str  # "section", "group" or "subgroup"
    audience: str  # its name
    subject: str
    teacher: str
    kind: SessionKind
    duration: int
    room_kind: str
    repeat: int  # 1, 2...: another session the same day today


@dataclass(frozen=True)
class Excluded:
    reason: Exclusion
    occurrence: Occurrence


@dataclass
class Built:
    instance: Instance
    current: tuple[Assignment, ...]
    occurrences: int  # distinct sessions read
    excluded: list[Excluded]
    unread: list[Unread]
    split_lessons: int  # lessons held twice a day today, made separate lessons
    weeks_b: int  # fortnightly sessions put in week B to avoid a collision
    fortnightly: int  # fortnightly sessions kept
    notes: list[str] = field(default_factory=list)


def room_kind(room: str) -> str:
    return ROOM_KINDS.get(room.split()[0], "standard")


def periods_of(start: time, end: time) -> tuple[int, int] | None:
    """(first period, duration) of a session on the grid, or None when off the grid."""
    starts = [p.start for p in GRID.periods]
    ends = [p.end for p in GRID.periods]
    if start not in starts or end not in ends:
        return None
    first, last = starts.index(start), ends.index(end)
    blocks = GRID.blocks
    same_block = any(first in block and last in block for block in blocks)
    return (first, last - first + 1) if same_block and last - first in (0, 1) else None


def build(extraction: Extraction, pseudonyms: Pseudonyms) -> Built:
    raw = extraction.sessions
    pseudonyms.assign(teachers={s.teacher for s in raw}, rooms={s.room for s in raw})
    occurrences = _occurrences(raw, pseudonyms)
    all_groups = sorted({s.group for s in raw})
    sections = _sections(all_groups)

    kept: list[tuple[Occurrence, tuple[str, str]]] = []  # with the audience (level, name)
    excluded: list[Excluded] = []
    for occ in occurrences:
        audience = _audience(occ, sections)
        reason = (
            Exclusion.NO_KIND
            if occ.kind is None
            else Exclusion.OFF_GRID
            if periods_of(occ.start, occ.end) is None
            else Exclusion.PARTIAL_SECTION
            if audience is None
            else None
        )
        if reason is not None or audience is None:
            excluded.append(Excluded(reason or Exclusion.PARTIAL_SECTION, occ))
        else:
            kept.append((occ, audience))

    return _instance(all_groups, sections, occurrences, kept, excluded, extraction.unread)


def _occurrences(raw: Iterable[RawSession], pseudonyms: Pseudonyms) -> list[Occurrence]:
    found: dict[Occurrence, set[str]] = defaultdict(set)
    for s in raw:
        key = Occurrence(
            day=s.day,
            start=s.start,
            end=s.end,
            subject=s.subject,
            teacher=pseudonyms.teacher(s.teacher),
            room=pseudonyms.room(s.room),
            room_kind=room_kind(s.room),
            kind=s.kind,
            fortnightly=s.fortnightly,
            groups=frozenset({s.group}) if s.subgroup else frozenset(),  # merged below
            subgroup=s.subgroup,
        )
        found[key].add(s.group)
    merged = (replace(key, groups=frozenset(groups)) for key, groups in found.items())
    return sorted(merged, key=_order)


def _order(o: Occurrence) -> tuple[object, ...]:
    return (GRID.days.index(o.day), o.start, sorted(o.groups), o.subgroup or "", o.subject)


def section_name(group: str) -> str:
    """``1 IAG 12`` -> ``1 IAG 1x``; ``3 Mkg 2`` -> ``3 Mkg``; ``1MP IDM`` -> itself."""
    m = _NUMBERED.match(group)
    if m is None:
        return group
    return f"{m[1]} {m[2]}x" if m[3] else m[1]


def _sections(groups: list[str]) -> list[frozenset[str]]:
    members: dict[str, set[str]] = defaultdict(set)
    for g in groups:
        members[section_name(g)].add(g)
    return sorted((frozenset(m) for m in members.values()), key=lambda m: sorted(m))


def _audience(occ: Occurrence, sections: list[frozenset[str]]) -> tuple[str, str] | None:
    """("subgroup" | "group" | "section", name), or None for part of a section."""
    if occ.subgroup:
        (group,) = occ.groups
        return ("subgroup", f"{group} {occ.subgroup}")
    if len(occ.groups) == 1:
        return ("group", next(iter(occ.groups)))
    section = next((s for s in sections if occ.groups == s), None)
    return ("section", _section_name(section)) if section else None


def _section_name(section: frozenset[str]) -> str:
    return section_name(next(iter(section)))


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name)


def _instance(
    all_groups: list[str],
    sections: list[frozenset[str]],
    occurrences: list[Occurrence],
    kept: list[tuple[Occurrence, tuple[str, str]]],
    excluded: list[Excluded],
    unread: list[Unread],
) -> Built:
    letters: dict[str, set[str]] = defaultdict(set)
    for occ, _ in kept:
        if occ.subgroup:
            letters[next(iter(occ.groups))].add(occ.subgroup)
    section_of = {g: s for s in sections for g in s}
    section_ids = {s: f"SEC-{i:02d}" for i, s in enumerate(sections, start=1)}

    def group_size(g: str) -> int:
        return SUBGROUP_SIZE * len(letters[g]) if letters.get(g) else GROUP_SIZE

    def size(occ: Occurrence) -> int:
        return SUBGROUP_SIZE if occ.subgroup else sum(group_size(g) for g in occ.groups)

    capacity: dict[str, int] = defaultdict(int)
    room_kinds: dict[str, str] = {}
    for occ in occurrences:
        capacity[occ.room] = max(capacity[occ.room], size(occ))
        room_kinds[occ.room] = occ.room_kind

    subject_ids = {
        s: f"MAT-{i:03d}" for i, s in enumerate(sorted({o.subject for o in occurrences}), 1)
    }

    # Lessons: audience, subject, teacher, kind, duration, room kind; one per same-day repeat.
    by_lesson: dict[LessonKey, list[Occurrence]] = defaultdict(list)
    for occ, (level, name) in kept:
        _, duration = periods_of(occ.start, occ.end) or (0, 0)
        assert occ.kind is not None
        key = LessonKey(level, name, occ.subject, occ.teacher, occ.kind, duration, occ.room_kind, 0)
        while any(o.day == occ.day for o in by_lesson[key]):
            key = key._replace(repeat=key.repeat + 1)
        by_lesson[key].append(occ)
    split = len({k._replace(repeat=0) for k in by_lesson if k.repeat})
    section_by_name = {_section_name(s): section_ids[s] for s in sections}

    lessons: list[Lesson] = []
    sessions_of: dict[str, list[Occurrence]] = {}
    for i, (key, occs) in enumerate(by_lesson.items(), start=1):
        weekly = sorted((o for o in occs if not o.fortnightly), key=_order)
        fortnightly = sorted((o for o in occs if o.fortnightly), key=_order)
        lesson_id = f"L-{i:04d}"
        lessons.append(
            Lesson(
                id=lesson_id,
                section_id=section_by_name[key.audience] if key.level == "section" else None,
                group_id=_slug(key.audience) if key.level == "group" else None,
                subgroup_id=_slug(key.audience) if key.level == "subgroup" else None,
                subject_id=subject_ids[key.subject],
                teacher_id=key.teacher,
                kind=key.kind,
                room_kind=key.room_kind,
                sessions_per_week=len(weekly),
                fortnightly_sessions=len(fortnightly),
                duration=key.duration,
            )
        )
        sessions_of[lesson_id] = weekly + fortnightly

    atoms_of_lesson = {
        lesson.id: _atoms(lesson, sections, section_ids, letters) for lesson in lessons
    }
    current, weeks_b = _current(lessons, sessions_of, atoms_of_lesson)

    instance = Instance(
        grid=GRID,
        weights=WEIGHTS,
        teachers=tuple(Teacher(id=t, name=t) for t in sorted({o.teacher for o in occurrences})),
        rooms=tuple(
            Room(id=r, name=r, capacity=max(capacity[r], 1), kind=room_kinds[r])
            for r in sorted(capacity)
        ),
        sections=tuple(Section(id=section_ids[s], name=_section_name(s)[:200]) for s in sections),
        groups=tuple(
            Group(
                id=_slug(g),
                name=g,
                section_id=section_ids[section_of[g]],
                size=None if letters.get(g) else GROUP_SIZE,
            )
            for g in all_groups
        ),
        subgroups=tuple(
            Subgroup(id=_slug(f"{g} {x}"), name=f"{g} {x}", group_id=_slug(g), size=SUBGROUP_SIZE)
            for g in all_groups
            for x in sorted(letters.get(g, ()))
        ),
        subjects=tuple(Subject(id=i, name=s) for s, i in subject_ids.items()),
        lessons=tuple(lessons),
    )
    return Built(
        instance=instance,
        current=tuple(current),
        occurrences=len(occurrences),
        excluded=excluded,
        unread=unread,
        split_lessons=split,
        weeks_b=weeks_b,
        fortnightly=sum(1 for o, _ in kept if o.fortnightly),
    )


def _atoms(
    lesson: Lesson,
    sections: list[frozenset[str]],
    section_ids: dict[frozenset[str], str],
    letters: dict[str, set[str]],
) -> set[str]:
    def of_group(g: str) -> set[str]:
        return {_slug(f"{g} {x}") for x in letters[g]} if letters.get(g) else {_slug(g)}

    if lesson.subgroup_id:
        return {lesson.subgroup_id}
    if lesson.group_id:
        group = next(g for s in sections for g in s if _slug(g) == lesson.group_id)
        return of_group(group)
    section = next(s for s, i in section_ids.items() if i == lesson.section_id)
    return {a for g in section for a in of_group(g)}


def _current(
    lessons: list[Lesson],
    sessions_of: dict[str, list[Occurrence]],
    atoms_of: dict[str, set[str]],
) -> tuple[list[Assignment], int]:
    """Assignments of today's timetable; week A or B for each fortnightly session."""
    taken: set[tuple[Week, Day, int, str]] = set()  # fortnightly occupation per week
    current: list[Assignment] = []
    weeks_b = 0
    pending = []
    for lesson in lessons:
        for index, occ in enumerate(sessions_of[lesson.id]):
            first, _ = periods_of(occ.start, occ.end) or (0, 0)
            pending.append((lesson, index, occ, first))
    for lesson, index, occ, first in sorted(pending, key=lambda p: (_order(p[2]), p[1])):
        week = None
        if index >= lesson.sessions_per_week:
            keys = {f"teacher:{lesson.teacher_id}", f"room:{occ.room}", *atoms_of[lesson.id]}
            slots = [(occ.day, p, k) for p in range(first, first + lesson.duration) for k in keys]
            week = Week.A if not any((Week.A, *s) in taken for s in slots) else Week.B
            weeks_b += week == Week.B
            taken.update((week, *s) for s in slots)
        current.append(
            Assignment(
                lesson_id=lesson.id,
                session_index=index,
                day=occ.day,
                start_period=first,
                room_id=occ.room,
                week=week,
            )
        )
    return current, weeks_b
