"""What the public pages show: the published sessions of one group, by name, and their
changes. A whitelist: no score, no log, no internal id but the audience's. Pure."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, time

from pydantic import BaseModel

from app.branding.models import PublicBranding
from app.public.calendar import Phase, TeachingWeek, WeekState
from app.versions.diff import Change, ChangeKind, Placement, lessons_of
from solver.models import Day, Instance, SessionKind, Week
from solver.result import Assignment


class PublicSubgroup(BaseModel):
    id: str
    name: str


class PublicGroup(BaseModel):
    id: str
    name: str
    subgroups: list[PublicSubgroup]


class PublicTerm(BaseModel):
    label: str
    starts_on: date | None
    ends_on: date | None
    holiday_weeks: list[date]


class PublicIndex(BaseModel):
    establishment: str
    term: PublicTerm
    groups: list[PublicGroup]
    branding: PublicBranding


class PublicPeriod(BaseModel):
    start: time
    end: time


class PublicSession(BaseModel):
    day: Day
    start_period: int
    duration: int
    week: Week | None
    subject: str
    kind: SessionKind
    room: str
    teacher: str
    audience: str
    colour: str | None


class PublicPlacement(BaseModel):
    day: Day
    start_period: int
    duration: int
    week: Week | None
    room: str
    teacher: str


class PublicChange(BaseModel):
    kind: ChangeKind
    subject: str
    moved: bool
    room_changed: bool
    teacher_changed: bool
    before: PublicPlacement | None
    after: PublicPlacement | None


class PublicChanges(BaseModel):
    published_at: datetime
    items: list[PublicChange]


class PublicTeachingWeek(BaseModel):
    number: int
    week: Week
    monday: date


class PublicWeek(BaseModel):
    """Where today falls in the term (``calendar.week_state``)."""

    today: date
    phase: Phase
    current: PublicTeachingWeek | None
    next: PublicTeachingWeek | None


class PublicTimetable(BaseModel):
    establishment: str
    term: PublicTerm
    published_at: datetime
    group: PublicGroup
    subgroup: PublicSubgroup | None
    days: list[Day]
    periods: list[PublicPeriod]
    sessions: list[PublicSession]
    week: PublicWeek | None
    changes: PublicChanges | None
    calendar: bool  # a feed exists (the term has both dates)


def groups(instance: Instance) -> list[PublicGroup]:
    return [
        PublicGroup(
            id=g.id,
            name=g.name,
            subgroups=[
                PublicSubgroup(id=s.id, name=s.name)
                for s in instance.subgroups
                if s.group_id == g.id
            ],
        )
        for g in instance.groups
    ]


def find(
    instance: Instance, group_id: str, subgroup_id: str | None
) -> tuple[PublicGroup, PublicSubgroup | None] | None:
    """The group and the subgroup, if the subgroup belongs to the group."""
    group = next((g for g in groups(instance) if g.id == group_id), None)
    if group is None:
        return None
    if subgroup_id is None:
        return group, None
    subgroup = next((s for s in group.subgroups if s.id == subgroup_id), None)
    return None if subgroup is None else (group, subgroup)


def _names(instance: Instance) -> dict[str, dict[str, str]]:
    return {
        "subject": {x.id: x.name for x in instance.subjects},
        "teacher": {x.id: x.name for x in instance.teachers},
        "room": {x.id: x.name for x in instance.rooms},
        "audience": {x.id: x.name for x in instance.sections}
        | {x.id: x.name for x in instance.groups}
        | {x.id: x.name for x in instance.subgroups},
    }


def sessions(
    instance: Instance,
    assignments: Sequence[Assignment],
    group_id: str,
    subgroup_id: str | None,
    colours: Mapping[str, str],
) -> list[PublicSession]:
    days = list(Day)
    names = _names(instance)
    lessons = {x.id: x for x in instance.lessons}
    wanted = lessons_of(instance, group_id, subgroup_id)
    out = [
        PublicSession(
            day=a.day,
            start_period=a.start_period,
            duration=lesson.duration,
            week=a.week,
            subject=names["subject"][lesson.subject_id],
            kind=lesson.kind,
            room=names["room"].get(a.room_id, a.room_id),
            teacher=names["teacher"][lesson.teacher_id],
            audience=names["audience"].get(lesson.audience.id, lesson.audience.id),
            colour=colours.get(lesson.subject_id),
        )
        for a in assignments
        if a.lesson_id in wanted and (lesson := lessons[a.lesson_id])
    ]
    return sorted(out, key=lambda s: (days.index(s.day), s.start_period, s.week or ""))


def _placement(p: Placement | None, names: dict[str, dict[str, str]]) -> PublicPlacement | None:
    if p is None:
        return None
    return PublicPlacement(
        day=p.day,
        start_period=p.start_period,
        duration=p.duration,
        week=p.week,
        room=names["room"].get(p.room_id, p.room_id),
        teacher=names["teacher"].get(p.teacher_id, p.teacher_id),
    )


def changes(old: Instance, new: Instance, items: Sequence[Change]) -> list[PublicChange]:
    """Changes by name: the old placement with the old version's names."""
    before, after = _names(old), _names(new)
    subjects = before["subject"] | after["subject"]
    return [
        PublicChange(
            kind=c.kind,
            subject=subjects.get(c.subject_id, c.subject_id),
            moved=c.moved,
            room_changed=c.room_changed,
            teacher_changed=c.teacher_changed,
            before=_placement(c.before, before),
            after=_placement(c.after, after),
        )
        for c in items
    ]


def _teaching(week: TeachingWeek | None) -> PublicTeachingWeek | None:
    if week is None:
        return None
    return PublicTeachingWeek(number=week.number, week=week.week, monday=week.monday)


def week(state: WeekState, today: date) -> PublicWeek:
    return PublicWeek(
        today=today,
        phase=state.phase,
        current=_teaching(state.current),
        next=_teaching(state.next),
    )
