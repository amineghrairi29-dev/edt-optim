"""Typed input models for the timetabling solver.

Every piece of data reaching the solver goes through these models. Field-level rules
live on each model; rules that link entities together (references, grid bounds, room
compatibility) are checked once on ``Instance``.

Students are nested: a ``Section`` (e.g. "L1 Gestion") holds ``Group``s, and a group may
be split into ``Subgroup``s (A / B for practicals). A group without subgroups acts as one
implicit subgroup. These smallest units are the *atoms*: a lesson targets a section, a
group or a subgroup, and covers the atoms below it. Two sessions clash when their
audiences share an atom.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import time
from enum import StrEnum
from typing import Annotated, Any, Literal, NamedTuple, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    ValidationError,
    ValidationInfo,
    field_serializer,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

Id = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RoomKind = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[a-z0-9_]+$")]


class FrozenModel(BaseModel):
    """Base for all solver data: immutable, unknown fields rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Day(StrEnum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


class TimeSlot(FrozenModel):
    """One cell of the grid: a day and the index of a period within that day."""

    day: Day
    period: int = Field(ge=0)


class Period(FrozenModel):
    """A teaching period. ``starts_block`` marks the first period after a break."""

    start: time
    end: time
    starts_block: bool = False

    @model_validator(mode="after")
    def _end_after_start(self) -> Self:
        if self.end <= self.start:
            raise ValueError(f"period end {self.end} must be after start {self.start}")
        return self


GRID_DUPLICATE_DAY = "duplicate_day"
GRID_FIRST_NOT_BLOCK = "first_period_not_block"
GRID_OVERLAP = "period_overlap"
GRID_CLOSED_OUTSIDE = "closed_outside_grid"


class TimeGrid(FrozenModel):
    """The weekly grid: which days are worked and the periods of each day.

    Periods are split into blocks (e.g. morning / afternoon). A multi-period session
    must fit inside one block so it never spans a break.

    ``closed``: slots where the establishment holds no session at all (e.g. Saturday
    afternoon), a hard rule for every lesson.
    """

    days: tuple[Day, ...] = Field(min_length=1)
    periods: tuple[Period, ...] = Field(min_length=1)
    closed: frozenset[TimeSlot] = frozenset()

    @model_validator(mode="after")
    def _check_grid(self) -> Self:
        errors: list[str] = []
        # Same problems, structured (in the error's ctx) so a reader can locate them.
        problems: list[dict[str, str | int]] = []
        duplicates = _duplicates(self.days)
        if duplicates:
            errors.append(f"duplicate days: {', '.join(duplicates)}")
            problems.extend({"kind": GRID_DUPLICATE_DAY, "day": str(d)} for d in duplicates)
        if not self.periods[0].starts_block:
            errors.append("the first period must start a block (starts_block=true)")
            problems.append({"kind": GRID_FIRST_NOT_BLOCK, "period": 0})
        for i, (prev, nxt) in enumerate(zip(self.periods, self.periods[1:], strict=False)):
            if nxt.start < prev.end:
                errors.append(f"period {i + 1} starts before period {i} ends")
                problems.append({"kind": GRID_OVERLAP, "period": i + 1})
        for slot in _sorted_slots(self.closed):
            if not self.contains(slot):
                errors.append(f"closed slot {slot.day} period {slot.period} is not in the grid")
                problems.append(
                    {"kind": GRID_CLOSED_OUTSIDE, "day": str(slot.day), "period": slot.period}
                )
        if errors:
            # Same type and message as a plain ValueError ("value_error", "Value error, ...").
            raise PydanticCustomError(
                "value_error",
                "Value error, {summary}",
                {"summary": "; ".join(errors), "grid_problems": problems},
            )
        return self

    @field_serializer("closed")
    def _closed_in_week_order(self, closed: frozenset[TimeSlot]) -> list[TimeSlot]:
        return _sorted_slots(closed)

    @property
    def blocks(self) -> tuple[tuple[int, ...], ...]:
        """Period indices grouped by block, e.g. ((0, 1), (2, 3))."""
        blocks: list[list[int]] = []
        for i, period in enumerate(self.periods):
            if period.starts_block or not blocks:
                blocks.append([])
            blocks[-1].append(i)
        return tuple(tuple(b) for b in blocks)

    @property
    def max_block_size(self) -> int:
        return max(len(b) for b in self.blocks)

    def contains(self, slot: TimeSlot) -> bool:
        return slot.day in self.days and slot.period < len(self.periods)


class Teacher(FrozenModel):
    """``unavailable`` slots are forbidden; ``avoid`` slots are allowed but penalised."""

    id: Id
    name: Name
    unavailable: frozenset[TimeSlot] = frozenset()
    avoid: frozenset[TimeSlot] = frozenset()


class Week(StrEnum):
    """Week of the two-week cycle. A weekly session is held in both; a fortnightly one
    ("Q", "par quinzaine") in only one of them, chosen by the solver."""

    A = "A"
    B = "B"


class SessionKind(StrEnum):
    """Kind of a teaching session."""

    C = "C"  # lecture ("cours"), usually a whole section in a lecture hall
    TD = "TD"  # tutorial ("travaux dirigés"), usually a group
    TP = "TP"  # practical ("travaux pratiques"), usually a subgroup in a lab
    CI = "CI"  # integrated course ("cours intégré")


class SessionRoomKinds(FrozenModel):
    """Default room kind of each session kind, for the whole establishment."""

    C: RoomKind = "amphi"
    TD: RoomKind = "standard"
    TP: RoomKind = "lab_info"
    CI: RoomKind = "standard"

    def of(self, kind: SessionKind) -> RoomKind:
        value: RoomKind = getattr(self, kind.value)
        return value


class SubjectRoomKinds(FrozenModel):
    """Room kind of a subject for some session kinds (e.g. TD in a language lab)."""

    C: RoomKind | None = None
    TD: RoomKind | None = None
    TP: RoomKind | None = None
    CI: RoomKind | None = None

    def of(self, kind: SessionKind) -> RoomKind | None:
        value: RoomKind | None = getattr(self, kind.value)
        return value


class Room(FrozenModel):
    id: Id
    name: Name
    capacity: PositiveInt
    kind: RoomKind = "standard"
    unavailable: frozenset[TimeSlot] = frozenset()


class Section(FrozenModel):
    """A cohort sharing its lectures, e.g. "L1 Gestion" (a track and a year)."""

    id: Id
    name: Name
    unavailable: frozenset[TimeSlot] = frozenset()


class Group(FrozenModel):
    """A tutorial group of a section.

    ``size`` is required for a group without subgroups, and forbidden for a group with
    subgroups (its size is then the sum of theirs); checked on ``Instance``.
    Every group belongs to a section; a group taught alone is the only group of its
    section (``solver.legacy`` converts documents written before sections existed).
    """

    id: Id
    name: Name
    section_id: Id
    size: PositiveInt | None = None
    unavailable: frozenset[TimeSlot] = frozenset()


class Subgroup(FrozenModel):
    """Part of a group for practicals (e.g. "A" and "B")."""

    id: Id
    name: Name
    group_id: Id
    size: PositiveInt
    unavailable: frozenset[TimeSlot] = frozenset()


class Subject(FrozenModel):
    """``room_kind`` applies to every session kind of the subject; ``room_kinds`` to the
    session kinds it names, first. Without either, the establishment's default applies."""

    id: Id
    name: Name
    room_kind: RoomKind | None = None
    room_kinds: SubjectRoomKinds = SubjectRoomKinds()


LESSON_AUDIENCE_ERROR = "lesson_audience"


# Hours per semester: a quarter of an hour at most finely (sessions of 1h15, 1h30...).
Hours = Annotated[float, Field(gt=0, le=2000, multiple_of=0.25)]


class Rhythm(FrozenModel):
    """A line of the rhythm table: ``volume_h`` hours per semester, for sessions of one
    period, are held as ``sessions_per_week`` weekly sessions and ``fortnightly_sessions``
    fortnightly ones. ``to_confirm`` marks lines computed rather than observed."""

    volume_h: Hours
    sessions_per_week: NonNegativeInt
    fortnightly_sessions: NonNegativeInt = 0
    to_confirm: bool = False

    @model_validator(mode="after")
    def _some_session(self) -> Self:
        if self.sessions_per_week + self.fortnightly_sessions == 0:
            raise PydanticCustomError(RHYTHM_NO_SESSION_ERROR, "a rhythm has at least one session")
        return self


RHYTHM_NO_SESSION_ERROR = "rhythm_no_session"
DUPLICATE_VOLUME_ERROR = "duplicate_volume"

# Defaults from a public management school (14-week semester, sessions of 1h30): 42 h
# = 2 sessions a week, 21 h = 1, 14 h and 7 h = fortnightly. The other lines are computed
# (volume = sessions a week x 14 x 1.5) and stay to be confirmed. See docs/decisions.md.
DEFAULT_RHYTHMS: tuple[Rhythm, ...] = (
    Rhythm(volume_h=7, sessions_per_week=0, fortnightly_sessions=1),
    Rhythm(volume_h=10.5, sessions_per_week=0, fortnightly_sessions=1, to_confirm=True),
    Rhythm(volume_h=14, sessions_per_week=0, fortnightly_sessions=1),
    Rhythm(volume_h=21, sessions_per_week=1),
    Rhythm(volume_h=31.5, sessions_per_week=1, fortnightly_sessions=1, to_confirm=True),
    Rhythm(volume_h=42, sessions_per_week=2),
    Rhythm(volume_h=63, sessions_per_week=3, to_confirm=True),
)


class Semester(FrozenModel):
    """How semester volumes become rhythms.

    ``weeks`` and ``period_hours`` (length of one period) describe the semester; the
    ``rhythms`` table is what converts a volume. A lesson of ``duration`` periods uses the
    line of ``volume_h / duration`` (42 h in blocks of two periods: the 21 h line).
    """

    weeks: PositiveInt = 14
    period_hours: Annotated[float, Field(gt=0, le=12, multiple_of=0.25)] = 1.5
    rhythms: tuple[Rhythm, ...] = DEFAULT_RHYTHMS

    @model_validator(mode="after")
    def _unique_volumes(self) -> Self:
        volumes = [r.volume_h for r in self.rhythms]
        repeated = sorted({v for v in volumes if volumes.count(v) > 1})
        if repeated:
            raise PydanticCustomError(
                DUPLICATE_VOLUME_ERROR,
                "the rhythm table has several lines for {volumes} h",
                {"volumes": ", ".join(f"{v:g}" for v in repeated)},
            )
        return self

    def rhythm(self, volume_h: float, duration: int) -> Rhythm | None:
        key = round(volume_h / duration, 6)
        return next((r for r in self.rhythms if round(r.volume_h, 6) == key), None)

    def volumes(self, duration: int) -> list[float]:
        """Volumes the table accepts for sessions of ``duration`` periods."""
        return sorted(r.volume_h * duration for r in self.rhythms)

    def no_rhythm(self, volume_h: float, duration: int) -> str | None:
        """Why the table cannot convert ``volume_h`` (None when it can)."""
        if self.rhythm(volume_h, duration) is not None:
            return None
        accepted = ", ".join(f"{v:g}" for v in self.volumes(duration))
        return (
            f"no rhythm for {volume_h:g} h per semester in sessions of {duration} period(s); "
            f"the rhythm table accepts {accepted} h"
        )


class Lesson(FrozenModel):
    """Teaching need: an audience studies a subject with a teacher.

    The audience is exactly one of ``section_id``, ``group_id`` and ``subgroup_id``.
    ``duration`` is the number of consecutive periods of each session. ``room_kind``,
    when set, overrides the subject's and the establishment's room kind.

    ``sessions_per_week`` sessions are held every week; ``fortnightly_sessions`` more
    ("Q") are held once per two-week cycle, in week A or B. At least one session:
    ``sessions_per_week`` may be 0 only with fortnightly sessions.

    Or ``volume_h``, hours per semester: both counts then come from the rhythm table of
    the ``Instance`` (``Semester``) and any value given for them is replaced.
    """

    id: Id
    section_id: Id | None = None
    group_id: Id | None = None
    subgroup_id: Id | None = None
    subject_id: Id
    teacher_id: Id
    kind: SessionKind = SessionKind.TD
    room_kind: RoomKind | None = None
    # Declared before sessions_per_week, whose validator reads them.
    fortnightly_sessions: NonNegativeInt = 0
    volume_h: Hours | None = None
    sessions_per_week: NonNegativeInt
    duration: PositiveInt = 1

    @model_validator(mode="before")
    @classmethod
    def _sessions_from_volume(cls, data: Any) -> Any:
        """With a volume, the sessions come from the establishment's rhythm table: the
        ``Instance`` fills them in. Alone, the lesson keeps 0 until then."""
        if isinstance(data, dict) and data.get("volume_h") is not None:
            data = {"sessions_per_week": 0, **data}
        return data

    @field_validator("sessions_per_week")
    @classmethod
    def _some_session(cls, value: int, info: ValidationInfo) -> int:
        if "volume_h" not in info.data or info.data["volume_h"] is not None:
            return value  # derived from the volume (or the volume itself is invalid)
        if value == 0 and not info.data.get("fortnightly_sessions"):
            # Same error as before fortnightly sessions existed (PositiveInt).
            raise PydanticCustomError(
                "greater_than", "Input should be greater than {gt}", {"gt": 0}
            )
        return value

    @model_validator(mode="after")
    def _one_audience(self) -> Self:
        given = [
            name
            for name in ("section_id", "group_id", "subgroup_id")
            if getattr(self, name) is not None
        ]
        if len(given) != 1:
            raise PydanticCustomError(
                LESSON_AUDIENCE_ERROR,
                "a lesson targets exactly one of section_id, group_id and subgroup_id "
                "(given: {given})",
                {"given": ", ".join(given) or "none"},
            )
        return self

    @property
    def session_count(self) -> int:
        """Sessions of the two-week cycle's numbering: weekly ones, then fortnightly ones."""
        return self.sessions_per_week + self.fortnightly_sessions

    @property
    def audience(self) -> AudienceRef:
        if self.section_id is not None:
            return AudienceRef("section", self.section_id)
        if self.group_id is not None:
            return AudienceRef("group", self.group_id)
        assert self.subgroup_id is not None
        return AudienceRef("subgroup", self.subgroup_id)


type Level = Literal["section", "group", "subgroup"]


class AudienceRef(NamedTuple):
    """What a lesson targets: a section, a group or a subgroup, by id."""

    level: Level
    id: str


class Atom(NamedTuple):
    """Smallest student unit: a subgroup, or a group without subgroups."""

    level: Literal["group", "subgroup"]
    id: str


class Weights(FrozenModel):
    """Weight of each soft criterion in the objective. 0 disables the criterion.

    Defaults are provisional (see docs/decisions.md).
    """

    group_gap: NonNegativeInt = 10  # per free period between two sessions of a group, same day
    teacher_gap: NonNegativeInt = 6  # same, for a teacher
    teacher_day: NonNegativeInt = 8  # per day a teacher has at least one session
    teacher_avoid: NonNegativeInt = 4  # per session period on a slot the teacher avoids
    lesson_spread: NonNegativeInt = 2  # per pair of sessions of a lesson on consecutive days
    # Off by default: an establishment turns them on.
    late_slot: NonNegativeInt = 0  # per session held in the last period of the day
    saturday: NonNegativeInt = 0  # per session period on Saturday


class Instance(FrozenModel):
    """Complete solver input."""

    grid: TimeGrid
    teachers: tuple[Teacher, ...]
    rooms: tuple[Room, ...] = Field(min_length=1)
    sections: tuple[Section, ...] = ()
    groups: tuple[Group, ...]
    subgroups: tuple[Subgroup, ...] = ()
    subjects: tuple[Subject, ...]
    lessons: tuple[Lesson, ...]
    weights: Weights = Weights()
    session_room_kinds: SessionRoomKinds = SessionRoomKinds()
    semester: Semester = Semester()

    @model_validator(mode="before")
    @classmethod
    def _rhythms_from_volumes(cls, data: Any) -> Any:
        """Lessons given in hours per semester get their sessions from the rhythm table.
        A volume the table does not know is reported by the consistency check."""
        if not isinstance(data, dict) or not isinstance(data.get("lessons"), list | tuple):
            return data
        try:
            semester = Semester.model_validate(data.get("semester", {}))
        except ValidationError:
            return data  # reported on the semester field
        lessons = []
        for lesson in data["lessons"]:
            if isinstance(lesson, dict) and lesson.get("volume_h") is not None:
                lesson = dict(lesson)
                try:
                    rhythm = semester.rhythm(
                        float(lesson["volume_h"]), int(lesson.get("duration", 1))
                    )
                except TypeError, ValueError, ZeroDivisionError:
                    rhythm = None  # reported on the lesson's fields
                lesson["sessions_per_week"] = rhythm.sessions_per_week if rhythm else 0
                lesson["fortnightly_sessions"] = rhythm.fortnightly_sessions if rhythm else 0
            lessons.append(lesson)
        return {**data, "lessons": lessons}

    @property
    def cycle(self) -> tuple[Week, ...]:
        """Weeks of the cycle: A and B once a lesson has fortnightly sessions, else only A
        (every week is the same, nothing changes for data without them)."""
        if any(lesson.fortnightly_sessions for lesson in self.lessons):
            return (Week.A, Week.B)
        return (Week.A,)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        issues = _consistency_issues(self)
        if issues:
            raise PydanticCustomError(
                CONSISTENCY_ERROR,
                "{summary}",
                {
                    "summary": "; ".join(i.message for i in issues),
                    "issues": [i.model_dump(mode="json") for i in issues],
                },
            )
        return self


CONSISTENCY_ERROR = "instance_consistency"


class IssueCode(StrEnum):
    DUPLICATE_ID = "duplicate_id"
    SLOT_OUTSIDE_GRID = "slot_outside_grid"
    AVOID_UNAVAILABLE_OVERLAP = "avoid_unavailable_overlap"
    UNKNOWN_SECTION = "unknown_section"
    UNKNOWN_GROUP = "unknown_group"
    UNKNOWN_SUBGROUP = "unknown_subgroup"
    GROUP_SIZE_MISSING = "group_size_missing"
    GROUP_SIZE_WITH_SUBGROUPS = "group_size_with_subgroups"
    EMPTY_AUDIENCE = "empty_audience"
    UNKNOWN_SUBJECT = "unknown_subject"
    UNKNOWN_TEACHER = "unknown_teacher"
    DURATION_EXCEEDS_BLOCK = "duration_exceeds_block"
    NO_COMPATIBLE_ROOM = "no_compatible_room"
    VOLUME_NO_RHYTHM = "volume_no_rhythm"


class Issue(FrozenModel):
    """One consistency problem of an ``Instance``, located on an entity for the interface."""

    code: IssueCode
    message: str
    entity: str  # teacher, room, section, group, subgroup, subject or lesson
    id: str


def consistency_issues(error: ValidationError) -> list[Issue]:
    """Structured issues carried by an ``Instance`` consistency error (empty if none)."""
    return [
        Issue.model_validate(issue)
        for detail in error.errors()
        if detail["type"] == CONSISTENCY_ERROR
        for issue in detail.get("ctx", {}).get("issues", [])
    ]


def _consistency_issues(instance: Instance) -> list[Issue]:
    issues: list[Issue] = []

    def add(code: IssueCode, entity: str, entity_id: str, message: str) -> None:
        issues.append(Issue(code=code, message=message, entity=entity, id=entity_id))

    for label, items in (
        ("teacher", instance.teachers),
        ("room", instance.rooms),
        ("section", instance.sections),
        ("group", instance.groups),
        ("subgroup", instance.subgroups),
        ("subject", instance.subjects),
        ("lesson", instance.lessons),
    ):
        for dup in _duplicates(item.id for item in items):
            add(IssueCode.DUPLICATE_ID, label, dup, f"duplicate {label} id '{dup}'")

    grid = instance.grid
    resources: tuple[tuple[str, Iterable[Teacher | Room | Section | Group | Subgroup]], ...] = (
        ("teacher", instance.teachers),
        ("room", instance.rooms),
        ("section", instance.sections),
        ("group", instance.groups),
        ("subgroup", instance.subgroups),
    )
    for label, owners in resources:
        for res in owners:
            for slot in _sorted_slots(res.unavailable):
                if not grid.contains(slot):
                    add(
                        IssueCode.SLOT_OUTSIDE_GRID,
                        label,
                        res.id,
                        f"{label} '{res.id}': unavailable slot {slot.day} "
                        f"period {slot.period} is outside the grid",
                    )

    for teacher in instance.teachers:
        for slot in _sorted_slots(teacher.avoid):
            if not grid.contains(slot):
                add(
                    IssueCode.SLOT_OUTSIDE_GRID,
                    "teacher",
                    teacher.id,
                    f"teacher '{teacher.id}': avoided slot {slot.day} "
                    f"period {slot.period} is outside the grid",
                )
        both = _sorted_slots(teacher.avoid & teacher.unavailable)
        if both:
            listed = ", ".join(f"{s.day} period {s.period}" for s in both)
            add(
                IssueCode.AVOID_UNAVAILABLE_OVERLAP,
                "teacher",
                teacher.id,
                f"teacher '{teacher.id}': slots both avoided and unavailable: {listed}",
            )

    sections = {s.id for s in instance.sections}
    group_ids = {g.id for g in instance.groups}
    split = {sub.group_id for sub in instance.subgroups}
    for group in instance.groups:
        where = f"group '{group.id}'"
        if group.section_id not in sections:
            add(
                IssueCode.UNKNOWN_SECTION,
                "group",
                group.id,
                f"{where}: unknown section '{group.section_id}'",
            )
        if group.id in split and group.size is not None:
            add(
                IssueCode.GROUP_SIZE_WITH_SUBGROUPS,
                "group",
                group.id,
                f"{where}: has subgroups, so its size is theirs; remove its own size",
            )
        if group.id not in split and group.size is None:
            add(
                IssueCode.GROUP_SIZE_MISSING,
                "group",
                group.id,
                f"{where}: a group without subgroups needs a size",
            )
    for sub in instance.subgroups:
        if sub.group_id not in group_ids:
            add(
                IssueCode.UNKNOWN_GROUP,
                "subgroup",
                sub.id,
                f"subgroup '{sub.id}': unknown group '{sub.group_id}'",
            )

    teachers = {t.id for t in instance.teachers}
    subjects = {s.id: s for s in instance.subjects}
    audiences = Audiences(instance)
    max_block = grid.max_block_size
    unknown_audience = {
        "section": IssueCode.UNKNOWN_SECTION,
        "group": IssueCode.UNKNOWN_GROUP,
        "subgroup": IssueCode.UNKNOWN_SUBGROUP,
    }

    for lesson in instance.lessons:
        where = f"lesson '{lesson.id}'"
        ref = lesson.audience
        audience = audiences.resolve(ref)
        subject = subjects.get(lesson.subject_id)
        if audience is None:
            add(
                unknown_audience[ref.level],
                "lesson",
                lesson.id,
                f"{where}: unknown {ref.level} '{ref.id}'",
            )
        elif not audience.atoms:
            add(
                IssueCode.EMPTY_AUDIENCE,
                "lesson",
                lesson.id,
                f"{where}: {ref.level} '{ref.id}' has no group",
            )
        if subject is None:
            add(
                IssueCode.UNKNOWN_SUBJECT,
                "lesson",
                lesson.id,
                f"{where}: unknown subject '{lesson.subject_id}'",
            )
        if lesson.teacher_id not in teachers:
            add(
                IssueCode.UNKNOWN_TEACHER,
                "lesson",
                lesson.id,
                f"{where}: unknown teacher '{lesson.teacher_id}'",
            )
        if lesson.duration > max_block:
            add(
                IssueCode.DURATION_EXCEEDS_BLOCK,
                "lesson",
                lesson.id,
                f"{where}: duration {lesson.duration} exceeds the largest block "
                f"({max_block} periods); a session cannot span a break",
            )
        if lesson.volume_h is not None and (
            reason := instance.semester.no_rhythm(lesson.volume_h, lesson.duration)
        ):
            add(IssueCode.VOLUME_NO_RHYTHM, "lesson", lesson.id, f"{where}: {reason}")
        if audience is not None and audience.atoms and subject is not None:
            kind = lesson_room_kind(instance, lesson, subject)
            if not any(
                room.kind == kind and room.capacity >= audience.size for room in instance.rooms
            ):
                add(
                    IssueCode.NO_COMPATIBLE_ROOM,
                    "lesson",
                    lesson.id,
                    f"{where}: no room of kind '{kind}' with capacity >= {audience.size}",
                )
    return issues


def lesson_room_kind(instance: Instance, lesson: Lesson, subject: Subject) -> RoomKind:
    """The one room kind of a lesson's sessions: the lesson's own, else the subject's for
    this session kind, else the subject's for every kind, else the establishment's."""
    return (
        lesson.room_kind
        or subject.room_kinds.of(lesson.kind)
        or subject.room_kind
        or instance.session_room_kinds.of(lesson.kind)
    )


@dataclass(frozen=True, slots=True)
class Audience:
    """The atoms a lesson covers, their total size and every slot one of them is off."""

    atoms: tuple[Atom, ...]
    size: int
    unavailable: frozenset[TimeSlot]


class Audiences:
    """Sections, groups and subgroups of an instance, indexed to resolve lesson audiences.

    An atom is unavailable when its subgroup, its group or its section is. Broken
    references are tolerated (validation runs on this): ``resolve`` returns None for an
    unknown audience.
    """

    def __init__(self, instance: Instance) -> None:
        self._sections = {s.id: s for s in instance.sections}
        self._groups = {g.id: g for g in instance.groups}
        self._subgroups = {s.id: s for s in instance.subgroups}
        self._group_subgroups: defaultdict[str, list[Subgroup]] = defaultdict(list)
        for sub in instance.subgroups:
            self._group_subgroups[sub.group_id].append(sub)
        self._section_groups: defaultdict[str, list[Group]] = defaultdict(list)
        for group in instance.groups:
            self._section_groups[group.section_id].append(group)
        self._order = instance.groups

    def _group_atoms(self, group: Group) -> list[tuple[Atom, int, frozenset[TimeSlot]]]:
        section = self._sections.get(group.section_id)
        inherited = group.unavailable | (section.unavailable if section else frozenset())
        subs = self._group_subgroups.get(group.id)
        if not subs:
            return [(Atom("group", group.id), group.size or 0, inherited)]
        return [(Atom("subgroup", s.id), s.size, s.unavailable | inherited) for s in subs]

    def resolve(self, ref: AudienceRef) -> Audience | None:
        items: list[tuple[Atom, int, frozenset[TimeSlot]]]
        match ref.level:
            case "section":
                if ref.id not in self._sections:
                    return None
                items = [a for g in self._section_groups[ref.id] for a in self._group_atoms(g)]
            case "group":
                group = self._groups.get(ref.id)
                if group is None:
                    return None
                items = self._group_atoms(group)
            case "subgroup":
                sub = self._subgroups.get(ref.id)
                if sub is None:
                    return None
                parent = self._groups.get(sub.group_id)
                if parent is None:
                    items = [(Atom("subgroup", sub.id), sub.size, sub.unavailable)]
                else:
                    items = [a for a in self._group_atoms(parent) if a[0].id == sub.id]
        return Audience(
            atoms=tuple(atom for atom, _, _ in items),
            size=sum(size for _, size, _ in items),
            unavailable=frozenset().union(*(off for _, _, off in items)),
        )

    def atoms(self) -> list[Atom]:
        """Every atom, in group order."""
        return [atom for group in self._order for atom, _, _ in self._group_atoms(group)]


def _sorted_slots(slots: Iterable[TimeSlot]) -> list[TimeSlot]:
    week = list(Day)
    return sorted(slots, key=lambda s: (week.index(s.day), s.period))


def _duplicates(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    dups: list[str] = []
    for value in values:
        if value in seen and value not in dups:
            dups.append(value)
        seen.add(value)
    return dups
