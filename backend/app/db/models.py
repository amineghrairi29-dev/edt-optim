"""Database schema.

Every business table carries ``establishment_id`` (multi-establishment arrives in V3) and
uses the solver's business id as the second part of a composite primary key
``(establishment_id, id)``. Composite foreign keys therefore make a reference to another
establishment's data impossible at the database level. Business foreign keys cascade on
update, so renaming an id can be allowed later without a migration (the V1 API does not
allow it). ``position`` keeps the order of the solver ``Instance``, so an import followed
by an export gives the same document back.

The solver models (``solver.models``) stay the source of truth for business rules; this
schema only stores them.
"""

import enum
import uuid
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.export.tiles import TileName
from app.versions.edits import EditKind
from solver.models import Day, SessionKind, Week
from solver.result import SolveMode, SolveReason, SolveStatus

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ID_LENGTH = 64
NAME_LENGTH = 200


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def _str_enum[E: enum.StrEnum](cls: type[E], name: str) -> Enum:
    """VARCHAR + CHECK constraint storing the enum values (no native PostgreSQL type)."""
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class SlotKind(enum.StrEnum):
    UNAVAILABLE = "unavailable"
    AVOID = "avoid"


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.RUNNING)


class RunKind(enum.StrEnum):
    REGULAR = "regular"  # the establishment's data
    SCENARIO = "scenario"  # a what-if scenario: its base with its changes
    CONTROL = "control"  # a scenario's base without changes, same duration (the control)


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _establishment_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"),
        primary_key=True,
        sort_order=-2,
    )


class Role(enum.StrEnum):
    """Role of a user in an establishment: admin (everything), reader (view and export)."""

    ADMIN = "admin"
    READER = "reader"


class TokenKind(enum.StrEnum):
    INVITE = "invite"
    PASSWORD_RESET = "password_reset"


EMAIL_LENGTH = 254
HASH_LENGTH = 64  # sha256, hex


class User(Base):
    """An account. ``email`` is stored normalised (stripped, lower case).

    ``is_superadmin`` (creating establishments) is granted by the command line only.
    """

    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(EMAIL_LENGTH), unique=True)
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    password_hash: Mapped[str] = mapped_column(Text)
    is_superadmin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()
    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UserSession(Base):
    """A server-side session. Only the sha256 of the cookie's token is stored: a leaked
    table cannot be replayed. Valid until ``expires_at`` (absolute) and while used at least
    once per idle timeout (sliding, from ``last_seen_at``)."""

    __tablename__ = "user_session"

    token_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    csrf_token: Mapped[str] = mapped_column(String(HASH_LENGTH))
    user_agent: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="joined")


class Membership(Base):
    __tablename__ = "membership"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[Role] = mapped_column(_str_enum(Role, "role"))
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(lazy="joined")


class AuthToken(Base):
    """A single-use link: an invitation to an establishment, or a password reset made by an
    admin. Only the sha256 of the token is stored; the link is shown once to its creator."""

    __tablename__ = "auth_token"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(HASH_LENGTH), unique=True)
    kind: Mapped[TokenKind] = mapped_column(_str_enum(TokenKind, "token_kind"))
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(EMAIL_LENGTH))
    role: Mapped[Role | None] = mapped_column(_str_enum(Role, "role"))  # invitations
    user_id: Mapped[uuid.UUID | None] = mapped_column(  # password resets
        ForeignKey("app_user.id", ondelete="CASCADE")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Establishment(Base):
    __tablename__ = "establishment"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # solver Weights
    # solver SessionRoomKinds: the default room kind of each session kind ({}: built-in).
    session_room_kinds: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    # solver Semester (weeks, period length, rhythm table); NULL: the built-in one.
    semester: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # First day of the semester: tells which real week is week A (step A2).
    semester_start: Mapped[date | None] = mapped_column(Date)
    # Natural-language constraints: an online model (Groq) may read the sentences, aliased
    # and masked (docs/decisions.md, phase D item 2). Off until an admin turns it on.
    nlp_online_allowed: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TimeGrid(Base):
    __tablename__ = "time_grid"

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    days: Mapped[list[str]] = mapped_column(ARRAY(String(3)))
    # Slots where the establishment holds no session: [{"day": "SAT", "period": 3}, ...]
    closed: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )

    periods: Mapped[list[Period]] = relationship(
        order_by="Period.index",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class Period(Base):
    __tablename__ = "period"
    __table_args__ = (CheckConstraint("index >= 0", name="index_non_negative"),)

    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("time_grid.establishment_id", ondelete="CASCADE"), primary_key=True
    )
    index: Mapped[int] = mapped_column(Integer, primary_key=True)
    start: Mapped[time] = mapped_column(Time)
    end: Mapped[time] = mapped_column(Time)
    starts_block: Mapped[bool]


class BusinessEntity:
    """Columns shared by business entities."""

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True, sort_order=-1)
    position: Mapped[int] = mapped_column(sort_order=-1)


def _name() -> Mapped[str]:
    return mapped_column(String(NAME_LENGTH))


def _slot_args(table: str, column: str) -> tuple[ForeignKeyConstraint, CheckConstraint]:
    return (
        ForeignKeyConstraint(
            ["establishment_id", column],
            [f"{table}.establishment_id", f"{table}.id"],
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        CheckConstraint("period >= 0", name="period_non_negative"),
    )


class Teacher(BusinessEntity, Base):
    __tablename__ = "teacher"

    name: Mapped[str] = _name()

    slots: Mapped[list[TeacherSlot]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class TeacherSlot(Base):
    __tablename__ = "teacher_slot"
    __table_args__ = _slot_args("teacher", "teacher_id")

    establishment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    teacher_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"), primary_key=True)
    period: Mapped[int] = mapped_column(primary_key=True)
    # One kind per slot: a slot cannot be both avoided and unavailable.
    kind: Mapped[SlotKind] = mapped_column(_str_enum(SlotKind, "slot_kind"))


class Room(BusinessEntity, Base):
    __tablename__ = "room"
    __table_args__ = (CheckConstraint("capacity > 0", name="capacity_positive"),)

    name: Mapped[str] = _name()
    capacity: Mapped[int]
    kind: Mapped[str] = mapped_column(String(ID_LENGTH))

    slots: Mapped[list[RoomSlot]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class RoomSlot(Base):
    __tablename__ = "room_slot"
    __table_args__ = _slot_args("room", "room_id")

    establishment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    room_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"), primary_key=True)
    period: Mapped[int] = mapped_column(primary_key=True)


def _reference_fk(column: str, table: str) -> ForeignKeyConstraint:
    # NO ACTION (checked at the end of the statement) rather than RESTRICT, so deleting an
    # establishment can cascade through lessons and their references in any order.
    return ForeignKeyConstraint(
        ["establishment_id", column],
        [f"{table}.establishment_id", f"{table}.id"],
        onupdate="CASCADE",
    )


class Section(BusinessEntity, Base):
    """A cohort sharing its lectures; every group belongs to one."""

    __tablename__ = "section"

    name: Mapped[str] = _name()

    slots: Mapped[list[SectionSlot]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class SectionSlot(Base):
    __tablename__ = "section_slot"
    __table_args__ = _slot_args("section", "section_id")

    establishment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    section_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"), primary_key=True)
    period: Mapped[int] = mapped_column(primary_key=True)


class StudentGroup(BusinessEntity, Base):
    """``group`` is a reserved SQL word; the API keeps the name ``groups``.

    ``size`` is NULL for a group split into subgroups (its size is theirs).
    """

    __tablename__ = "student_group"
    __table_args__ = (
        CheckConstraint("size > 0", name="size_positive"),
        _reference_fk("section_id", "section"),
        Index("ix_student_group_section", "establishment_id", "section_id"),
    )

    name: Mapped[str] = _name()
    section_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    size: Mapped[int | None]

    slots: Mapped[list[GroupSlot]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class GroupSlot(Base):
    __tablename__ = "group_slot"
    __table_args__ = _slot_args("student_group", "group_id")

    establishment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    group_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"), primary_key=True)
    period: Mapped[int] = mapped_column(primary_key=True)


class Subgroup(BusinessEntity, Base):
    """Part of a group for practicals (e.g. "A" and "B")."""

    __tablename__ = "subgroup"
    __table_args__ = (
        CheckConstraint("size > 0", name="size_positive"),
        _reference_fk("group_id", "student_group"),
        Index("ix_subgroup_group", "establishment_id", "group_id"),
    )

    name: Mapped[str] = _name()
    group_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    size: Mapped[int]

    slots: Mapped[list[SubgroupSlot]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class SubgroupSlot(Base):
    __tablename__ = "subgroup_slot"
    __table_args__ = _slot_args("subgroup", "subgroup_id")

    establishment_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    subgroup_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"), primary_key=True)
    period: Mapped[int] = mapped_column(primary_key=True)


class Subject(BusinessEntity, Base):
    __tablename__ = "subject"

    name: Mapped[str] = _name()
    # NULL: the establishment's default room kind of each session kind.
    room_kind: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    # Room kind of one session kind, before ``room_kind`` (solver SubjectRoomKinds).
    room_kind_c: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    room_kind_td: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    room_kind_tp: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    room_kind_ci: Mapped[str | None] = mapped_column(String(ID_LENGTH))


class SubjectColour(Base):
    """Tile colour of a subject (UI side: never part of the solver ``Instance``).

    Given when the subject is created (first free colour of the establishment), then
    changed only by the user. No foreign key to ``subject``: the colour outlives the
    subject, so a past run that still shows it keeps its colour, and an import that
    replaces the data keeps the colours of the subjects it brings back.
    """

    __tablename__ = "subject_colour"

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    subject_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    colour: Mapped[TileName] = mapped_column(_str_enum(TileName, "tile_name"))


class Lesson(BusinessEntity, Base):
    __tablename__ = "lesson"
    __table_args__ = (
        _reference_fk("section_id", "section"),
        _reference_fk("group_id", "student_group"),
        _reference_fk("subgroup_id", "subgroup"),
        _reference_fk("subject_id", "subject"),
        _reference_fk("teacher_id", "teacher"),
        # Lookups "which lessons use this teacher / group / subject" (delete checks).
        Index("ix_lesson_section", "establishment_id", "section_id"),
        Index("ix_lesson_group", "establishment_id", "group_id"),
        Index("ix_lesson_subgroup", "establishment_id", "subgroup_id"),
        Index("ix_lesson_subject", "establishment_id", "subject_id"),
        Index("ix_lesson_teacher", "establishment_id", "teacher_id"),
        # Either a semester volume (sessions resolved from the rhythm table) or a rhythm
        # given in sessions, with at least one session.
        CheckConstraint(
            "(volume_h IS NULL) <> (sessions_per_week IS NULL)", name="volume_or_sessions"
        ),
        CheckConstraint(
            "volume_h IS NOT NULL OR sessions_per_week + fortnightly_sessions > 0",
            name="sessions_positive",
        ),
        CheckConstraint("sessions_per_week >= 0", name="sessions_non_negative"),
        CheckConstraint("fortnightly_sessions >= 0", name="fortnightly_non_negative"),
        CheckConstraint("volume_h > 0", name="volume_positive"),
        CheckConstraint("duration > 0", name="duration_positive"),
        CheckConstraint("num_nonnulls(section_id, group_id, subgroup_id) = 1", name="one_audience"),
    )

    # The audience: exactly one of the three.
    section_id: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    group_id: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    subgroup_id: Mapped[str | None] = mapped_column(String(ID_LENGTH))
    kind: Mapped[SessionKind] = mapped_column(
        _str_enum(SessionKind, "session_kind"), default=SessionKind.TD, server_default="TD"
    )
    room_kind: Mapped[str | None] = mapped_column(String(ID_LENGTH))  # overrides the subject
    subject_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    teacher_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    sessions_per_week: Mapped[int | None]  # NULL when the lesson is given in volume_h
    fortnightly_sessions: Mapped[int] = mapped_column(default=0, server_default="0")
    volume_h: Mapped[float | None] = mapped_column(Numeric(6, 2, asdecimal=False))
    duration: Mapped[int]


class SolveRun(Base):
    """One solver job (filled from step 6, by the worker).

    ``instance_snapshot`` keeps the solved Instance: the data can change afterwards and
    the timetable must stay readable.
    """

    __tablename__ = "solve_run"
    __table_args__ = (
        # At most one queued or running solve per establishment (race-free 409).
        Index(
            "uq_solve_run_one_active",
            "establishment_id",
            unique=True,
            # A scenario's control runs beside it (sent together).
            postgresql_where=text("job_status IN ('queued', 'running') AND kind <> 'control'"),
        ),
        Index("ix_solve_run_control", "establishment_id", "base_digest"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[RunKind] = mapped_column(
        _str_enum(RunKind, "run_kind"), default=RunKind.REGULAR, server_default="regular"
    )
    scenario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scenario.id", ondelete="CASCADE"), index=True
    )
    # SCENARIO: the changes as they were at launch (the scenario may change afterwards).
    scenario_changes: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # SCENARIO and CONTROL: digest of the frozen base, to find a control to reuse.
    base_digest: Mapped[str | None] = mapped_column(String(64))
    job_status: Mapped[JobStatus] = mapped_column(
        _str_enum(JobStatus, "job_status"), default=JobStatus.QUEUED
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)  # time_limit_s, seed, num_workers
    requested_mode: Mapped[SolveMode] = mapped_column(_str_enum(SolveMode, "requested_mode"))
    instance_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    mode: Mapped[SolveMode | None] = mapped_column(_str_enum(SolveMode, "mode"))
    fallback_used: Mapped[bool | None]
    status: Mapped[SolveStatus | None] = mapped_column(_str_enum(SolveStatus, "solve_status"))
    reason: Mapped[SolveReason | None] = mapped_column(_str_enum(SolveReason, "reason"))
    stats: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    objective_value: Mapped[int | None]
    best_bound: Mapped[int | None]
    score: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Why no timetable (solver.diagnosis), when the solver found none.
    diagnosis: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(  # who started it (null before auth)
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    creator: Mapped[User | None] = relationship(lazy="joined")


class Scenario(Base):
    """A what-if scenario of a term: a frozen base and a list of changes (solver.scenario).
    The base is a copy of a version's Instance: neither the version nor the data change."""

    __tablename__ = "scenario"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    term_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("term.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(NAME_LENGTH))
    # use_alter: scenario -> version -> solve run -> scenario is a cycle (create/drop order).
    base_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("timetable_version.id", ondelete="SET NULL", use_alter=True)
    )
    base_version_number: Mapped[int]
    base_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    base_digest: Mapped[str] = mapped_column(String(64))
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Assignment(Base):
    """A placed session of a run. No foreign key to lessons or rooms: it belongs to the
    run's snapshot, not to the live data."""

    __tablename__ = "assignment"

    solve_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("solve_run.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    session_index: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"))
    start_period: Mapped[int]
    room_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    week: Mapped[Week | None] = mapped_column(_str_enum(Week, "week"))  # NULL: every week


class VersionStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class Term(Base):
    """A semester of an establishment: its timetable versions belong to it."""

    __tablename__ = "term"
    __table_args__ = (
        Index("uq_term_label", "establishment_id", "label", unique=True),
        CheckConstraint("ends_on > starts_on", name="ends_after_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(NAME_LENGTH))
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    # Mondays of the weeks without classes: they do not count in the A/B cycle.
    holiday_weeks: Mapped[list[date]] = mapped_column(
        ARRAY(Date), default=list, server_default=text("'{}'::date[]")
    )
    created_at: Mapped[datetime] = _created_at()


class TimetableVersion(Base):
    """A timetable of a term: draft, then published (one per term), then archived.

    It keeps its own copy of the Instance (a teacher change edits it) and of its sessions:
    it stays readable whatever happens to the live data or to the solve it came from.
    ``revision`` counts the edits of a draft (optimistic concurrency).
    """

    __tablename__ = "timetable_version"
    __table_args__ = (
        # One published version per term (race-free 409).
        Index(
            "uq_timetable_version_one_published",
            "term_id",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
        Index("uq_timetable_version_number", "term_id", "number", unique=True),
        CheckConstraint("status = 'draft' OR published_at IS NOT NULL", name="published_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("term.id", ondelete="CASCADE"))
    number: Mapped[int]
    status: Mapped[VersionStatus] = mapped_column(
        _str_enum(VersionStatus, "version_status"), default=VersionStatus.DRAFT
    )
    revision: Mapped[int] = mapped_column(default=0, server_default="0")
    source_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("solve_run.id", ondelete="SET NULL")
    )
    parent_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("timetable_version.id", ondelete="SET NULL")
    )
    instance_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    score: Mapped[dict[str, Any]] = mapped_column(JSONB)  # ScoreReport of its sessions
    # From a scenario: the changes it depends on (publication asks to confirm those
    # absent from the data).
    scenario_changes: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    published_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    creator: Mapped[User | None] = relationship(foreign_keys=[created_by], lazy="joined")
    publisher: Mapped[User | None] = relationship(foreign_keys=[published_by], lazy="joined")


class VersionAssignment(Base):
    """A placed session of a version (no foreign key: it belongs to the version's snapshot)."""

    __tablename__ = "version_assignment"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("timetable_version.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    session_index: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[Day] = mapped_column(_str_enum(Day, "day"))
    start_period: Mapped[int]
    room_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    week: Mapped[Week | None] = mapped_column(_str_enum(Week, "week"))  # NULL: every week


class TimetableEdit(Base):
    """A manual edit of a draft, kept for learning the users' preferences later: raw facts
    only. It outlives its draft (``version_id`` set to NULL)."""

    __tablename__ = "timetable_edit"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE"), index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("timetable_version.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()
    kind: Mapped[EditKind] = mapped_column(_str_enum(EditKind, "edit_kind"))
    lesson_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    session_index: Mapped[int]
    before: Mapped[dict[str, Any]] = mapped_column(JSONB)
    after: Mapped[dict[str, Any]] = mapped_column(JSONB)
    after_publication: Mapped[bool]  # the draft revises a published version
    revision: Mapped[int]  # the draft's revision this edit produced
    score_before: Mapped[dict[str, Any]] = mapped_column(
        JSONB
    )  # {total, criteria: {name: penalty}}
    score_after: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User | None] = relationship(lazy="joined")


class PublicLink(Base):
    """The token of an establishment's public timetable pages (one at most).

    Kept in clear: an admin shows the link again and reprints the QR codes. Regenerating
    replaces it (the old link stops working); revoking deletes the row.
    """

    __tablename__ = "public_link"

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()


class EstablishmentBranding(Base):
    """The charter of an establishment, as the administration typed it (one at most).

    The colours served are computed at read time (app.branding.palette): a colour below AA
    on a theme is fixed there, never stored. No row: the Zellige defaults.
    """

    __tablename__ = "establishment_branding"
    __table_args__ = tuple(
        CheckConstraint(f"{column} ~ '^#[0-9A-F]{{6}}$'", name=f"{column}_hex")
        for column in ("primary_color", "secondary_color", "accent_color")
    )

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    primary_color: Mapped[str] = mapped_column(String(7))
    secondary_color: Mapped[str] = mapped_column(String(7))
    accent_color: Mapped[str] = mapped_column(String(7))
    font_heading: Mapped[str] = mapped_column(String(40))  # app.branding.fonts.FontKey
    font_text: Mapped[str] = mapped_column(String(40))
    preset: Mapped[str | None] = mapped_column(String(40))  # the preset it started from
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EstablishmentLogo(Base):
    """The logo of an establishment: a PNG re-encoded by app.branding.logo (one at most)."""

    __tablename__ = "establishment_logo"
    __table_args__ = (
        CheckConstraint("width BETWEEN 1 AND 1024 AND height BETWEEN 1 AND 1024", name="size"),
    )

    establishment_id: Mapped[uuid.UUID] = _establishment_fk()
    content: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(String(64))
    width: Mapped[int]
    height: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class NamingKind(enum.StrEnum):
    ALIAS = "alias"  # a spelling of a group
    SECTION = "section"  # groups taught together


class NamingDecision(enum.StrEnum):
    ACCEPTED = "accepted"
    REFUSED = "refused"


class GroupAlias(Base):
    """A decision of the administration on the group names of an import (app.naming),
    remembered for the next imports of the establishment. Names are stored as keys
    (app.naming.names.key): one decision holds for every spelling of the same name.

    ``alias``: ``alias_key`` is ``group_key`` (accepted) or is not (refused).
    ``section``: the groups of ``group_keys`` form ``section_name`` (accepted) or not.
    ``key`` is a digest of the content: one row per decision, the latest one wins.
    """

    __tablename__ = "group_alias"
    __table_args__ = (
        UniqueConstraint("establishment_id", "key"),
        CheckConstraint(
            "(kind = 'alias' AND alias_key IS NOT NULL AND group_key IS NOT NULL"
            " AND group_keys IS NULL AND section_name IS NULL)"
            " OR (kind = 'section' AND alias_key IS NULL AND group_key IS NULL"
            " AND cardinality(group_keys) >= 2"
            " AND (decision = 'refused' OR section_name IS NOT NULL))",
            name="shape",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Indexed by the unique constraint, which starts with it.
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(String(64))
    kind: Mapped[NamingKind] = mapped_column(_str_enum(NamingKind, "naming_kind"))
    decision: Mapped[NamingDecision] = mapped_column(_str_enum(NamingDecision, "naming_decision"))
    alias_key: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    group_key: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    group_keys: Mapped[list[str] | None] = mapped_column(ARRAY(String(NAME_LENGTH)))
    section_name: Mapped[str | None] = mapped_column(String(NAME_LENGTH))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created_at()


class NlpTarget(enum.StrEnum):
    """Where a sentence was typed: a scenario, or the teachers' page (unavailability)."""

    SCENARIO = "scenario"
    UNAVAILABILITY = "unavailability"


class NlpInterpretation(Base):
    """A sentence typed by an admin and what it was read as: the journal (phase D, item 2).
    Read by the establishment's admins; rows older than ``nlp_journal_days`` are purged.
    The sentence stays in the database; ``sent`` is what a model received (aliases, masks)."""

    __tablename__ = "nlp_interpretation"
    __table_args__ = (Index(None, "establishment_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    establishment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("establishment.id", ondelete="CASCADE")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL")
    )
    target: Mapped[NlpTarget] = mapped_column(_str_enum(NlpTarget, "nlp_target"))
    term_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("term.id", ondelete="CASCADE"))
    scenario_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scenario.id", ondelete="CASCADE")
    )
    sentence: Mapped[str] = mapped_column(Text)
    sent: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(16))
    model: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[JobStatus] = mapped_column(_str_enum(JobStatus, "nlp_status"))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # changes, questions
    error: Mapped[str | None] = mapped_column(String(32))
    decisions: Mapped[list[str] | None] = mapped_column(JSONB)  # one per change
    created_at: Mapped[datetime] = _created_at()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
