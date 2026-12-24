"""Conversions between database rows and solver models.

The solver models stay the source of truth: rows are turned into solver models (or into
the raw dict of an ``Instance``) and validated by them. Nothing here re-implements a
business rule.
"""

import uuid
from typing import Any

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.db import models as db
from app.errors import ErrorItem, unprocessable
from solver import models as sm

WEEK = list(sm.Day)


def _slots(rows: list[Any]) -> list[dict[str, Any]]:
    """Slots as JSON-able dicts, in week order (stable export)."""
    ordered = sorted(rows, key=lambda r: (WEEK.index(r.day), r.period))
    return [{"day": r.day.value, "period": r.period} for r in ordered]


# --- rows -> raw dicts (input of the solver models) ------------------------------------


def teacher_data(row: db.Teacher) -> dict[str, Any]:
    by_kind = {kind: _slots([s for s in row.slots if s.kind is kind]) for kind in db.SlotKind}
    return {
        "id": row.id,
        "name": row.name,
        "unavailable": by_kind[db.SlotKind.UNAVAILABLE],
        "avoid": by_kind[db.SlotKind.AVOID],
    }


def room_data(row: db.Room) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "capacity": row.capacity,
        "kind": row.kind,
        "unavailable": _slots(row.slots),
    }


def section_data(row: db.Section) -> dict[str, Any]:
    return {"id": row.id, "name": row.name, "unavailable": _slots(row.slots)}


def group_data(row: db.StudentGroup) -> dict[str, Any]:
    data: dict[str, Any] = {"id": row.id, "name": row.name, "section_id": row.section_id}
    if row.size is not None:
        data["size"] = row.size
    data["unavailable"] = _slots(row.slots)
    return data


def subgroup_data(row: db.Subgroup) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "group_id": row.group_id,
        "size": row.size,
        "unavailable": _slots(row.slots),
    }


# Subject column of the room kind of each session kind.
_SUBJECT_KIND_COLUMN = {
    sm.SessionKind.C: "room_kind_c",
    sm.SessionKind.TD: "room_kind_td",
    sm.SessionKind.TP: "room_kind_tp",
    sm.SessionKind.CI: "room_kind_ci",
}


def subject_data(row: db.Subject) -> dict[str, Any]:
    data: dict[str, Any] = {"id": row.id, "name": row.name, "room_kind": row.room_kind}
    by_kind = {
        kind.value: getattr(row, column)
        for kind, column in _SUBJECT_KIND_COLUMN.items()
        if getattr(row, column) is not None
    }
    if by_kind:
        data["room_kinds"] = by_kind
    return data


def lesson_data(row: db.Lesson) -> dict[str, Any]:
    data: dict[str, Any] = {"id": row.id}
    for key in ("section_id", "group_id", "subgroup_id"):
        if getattr(row, key) is not None:
            data[key] = getattr(row, key)
    data |= {
        "subject_id": row.subject_id,
        "teacher_id": row.teacher_id,
        "sessions_per_week": row.sessions_per_week,
        "duration": row.duration,
        "kind": row.kind.value,
    }
    if row.room_kind is not None:
        data["room_kind"] = row.room_kind
    return data


def grid_data(row: db.TimeGrid) -> dict[str, Any]:
    return {
        "days": list(row.days),
        "periods": [
            {"start": p.start.isoformat(), "end": p.end.isoformat(), "starts_block": p.starts_block}
            for p in row.periods
        ],
    }


# --- solver models -> rows -------------------------------------------------------------


def write_teacher(session: Session, row: db.Teacher, teacher: sm.Teacher) -> None:
    """Copy ``teacher`` into ``row``. The caller checks avoid / unavailable overlap first:
    one row per slot cannot hold both kinds."""
    row.name = teacher.name
    _replace_slots(
        session,
        row.slots,
        [
            db.TeacherSlot(day=s.day, period=s.period, kind=db.SlotKind.UNAVAILABLE)
            for s in teacher.unavailable
        ]
        + [
            db.TeacherSlot(day=s.day, period=s.period, kind=db.SlotKind.AVOID)
            for s in teacher.avoid
        ],
    )


def write_room(session: Session, row: db.Room, room: sm.Room) -> None:
    row.name, row.capacity, row.kind = room.name, room.capacity, room.kind
    _replace_slots(
        session, row.slots, [db.RoomSlot(day=s.day, period=s.period) for s in room.unavailable]
    )


def write_section(session: Session, row: db.Section, section: sm.Section) -> None:
    row.name = section.name
    _replace_slots(
        session,
        row.slots,
        [db.SectionSlot(day=s.day, period=s.period) for s in section.unavailable],
    )


def write_group(session: Session, row: db.StudentGroup, group: sm.Group) -> None:
    row.name, row.section_id, row.size = group.name, group.section_id, group.size
    _replace_slots(
        session, row.slots, [db.GroupSlot(day=s.day, period=s.period) for s in group.unavailable]
    )


def write_subgroup(session: Session, row: db.Subgroup, subgroup: sm.Subgroup) -> None:
    row.name, row.group_id, row.size = subgroup.name, subgroup.group_id, subgroup.size
    _replace_slots(
        session,
        row.slots,
        [db.SubgroupSlot(day=s.day, period=s.period) for s in subgroup.unavailable],
    )


def write_subject(_: Session, row: db.Subject, subject: sm.Subject) -> None:
    row.name, row.room_kind = subject.name, subject.room_kind
    for kind, column in _SUBJECT_KIND_COLUMN.items():
        setattr(row, column, getattr(subject.room_kinds, kind.value))


NOT_SUPPORTED_YET = "not_supported_yet"


def _not_supported_yet(what: str, entity: str | None = None, entity_id: str | None = None) -> None:
    # The solver handles fortnightly sessions and volumes (step A2); the database stores
    # them in a later commit. Refuse clearly rather than drop them.
    where = f"{entity} '{entity_id}': " if entity else ""
    message = f"{where}{what} cannot be saved yet"
    raise unprocessable(
        message, [ErrorItem(code=NOT_SUPPORTED_YET, message=message, entity=entity, id=entity_id)]
    )


def _check_lesson_storable(lesson: sm.Lesson) -> None:
    if lesson.volume_h is not None:
        _not_supported_yet("a volume per semester", "lesson", lesson.id)
    if lesson.fortnightly_sessions:
        _not_supported_yet("fortnightly sessions", "lesson", lesson.id)


def write_lesson(_: Session, row: db.Lesson, lesson: sm.Lesson) -> None:
    _check_lesson_storable(lesson)
    row.section_id, row.group_id, row.subgroup_id = (
        lesson.section_id,
        lesson.group_id,
        lesson.subgroup_id,
    )
    row.subject_id, row.teacher_id = lesson.subject_id, lesson.teacher_id
    row.sessions_per_week, row.duration = lesson.sessions_per_week, lesson.duration
    row.kind, row.room_kind = lesson.kind, lesson.room_kind


def _replace_slots[S](session: Session, current: list[S], new: list[S]) -> None:
    if current:
        current.clear()
        # Delete the old rows before inserting new ones with possibly the same key.
        session.flush()
    current.extend(new)


def write_grid(session: Session, establishment_id: uuid.UUID, grid: sm.TimeGrid) -> None:
    current = session.get(db.TimeGrid, establishment_id)
    if current is not None:
        session.delete(current)
        session.flush()
    session.add(
        db.TimeGrid(
            establishment_id=establishment_id,
            days=[d.value for d in grid.days],
            periods=[
                db.Period(index=i, start=p.start, end=p.end, starts_block=p.starts_block)
                for i, p in enumerate(grid.periods)
            ],
        )
    )
    session.flush()


# --- whole instance --------------------------------------------------------------------


def _rows[R: db.Base](session: Session, cls: type[R], establishment_id: uuid.UUID) -> list[R]:
    return list(
        session.scalars(
            select(cls)
            .where(cls.establishment_id == establishment_id)  # type: ignore[attr-defined]
            .order_by(cls.position)  # type: ignore[attr-defined]
        )
    )


def instance_data(session: Session, establishment: db.Establishment) -> dict[str, Any]:
    """The establishment's data as a raw Instance dict (not validated).

    Used for export, so incomplete data can still be saved; ``grid`` is absent while
    the establishment has none.
    """
    eid = establishment.id
    data: dict[str, Any] = {}
    grid = session.get(db.TimeGrid, eid)
    if grid is not None:
        data["grid"] = grid_data(grid)
    data["teachers"] = [teacher_data(r) for r in _rows(session, db.Teacher, eid)]
    data["rooms"] = [room_data(r) for r in _rows(session, db.Room, eid)]
    data["sections"] = [section_data(r) for r in _rows(session, db.Section, eid)]
    data["groups"] = [group_data(r) for r in _rows(session, db.StudentGroup, eid)]
    data["subgroups"] = [subgroup_data(r) for r in _rows(session, db.Subgroup, eid)]
    data["subjects"] = [subject_data(r) for r in _rows(session, db.Subject, eid)]
    data["lessons"] = [lesson_data(r) for r in _rows(session, db.Lesson, eid)]
    data["weights"] = dict(establishment.weights)
    data["session_room_kinds"] = dict(establishment.session_room_kinds)
    return data


def load_instance(session: Session, establishment: db.Establishment) -> sm.Instance:
    """Validated Instance; raises ``pydantic.ValidationError`` when the data is invalid."""
    return sm.Instance.model_validate(instance_data(session, establishment))


def is_empty(session: Session, establishment_id: uuid.UUID) -> bool:
    return not any(
        session.scalar(select(exists().where(t.establishment_id == establishment_id)))
        for t in _INSTANCE_TABLES
    )


_INSTANCE_TABLES: tuple[Any, ...] = (
    # Referencing tables first: lessons, then subgroups, groups and sections. Slots and
    # periods cascade.
    db.Lesson,
    db.Teacher,
    db.Room,
    db.Subgroup,
    db.StudentGroup,
    db.Section,
    db.Subject,
    db.TimeGrid,
)
_CASCADED: tuple[type, ...] = (
    db.TeacherSlot,
    db.RoomSlot,
    db.SectionSlot,
    db.GroupSlot,
    db.SubgroupSlot,
    db.Period,
)


def clear_instance(session: Session, establishment_id: uuid.UUID) -> None:
    session.flush()
    for table in _INSTANCE_TABLES:
        session.execute(delete(table).where(table.establishment_id == establishment_id))
    # Bulk deletes bypass the identity map: drop the deleted objects from it, so new rows
    # with the same keys can be added in this session.
    deleted: tuple[type[Any], ...] = (*_INSTANCE_TABLES, *_CASCADED)
    for obj in list(session.identity_map.values()):
        if isinstance(obj, deleted) and obj.establishment_id == establishment_id:
            session.expunge(obj)


def store_instance(
    session: Session, establishment: db.Establishment, instance: sm.Instance
) -> None:
    """Write a validated Instance into an empty establishment, keeping its order."""
    if instance.semester != sm.Semester():
        _not_supported_yet("a semester and rhythm table")
    for lesson in instance.lessons:  # before writing anything
        _check_lesson_storable(lesson)
    eid = establishment.id
    write_grid(session, eid, instance.grid)
    establishment.weights = instance.weights.model_dump()
    establishment.session_room_kinds = instance.session_room_kinds.model_dump()
    for position, teacher in enumerate(instance.teachers):
        t_row = db.Teacher(establishment_id=eid, id=teacher.id, position=position)
        write_teacher(session, t_row, teacher)
        session.add(t_row)
    for position, room in enumerate(instance.rooms):
        r_row = db.Room(establishment_id=eid, id=room.id, position=position)
        write_room(session, r_row, room)
        session.add(r_row)
    for position, section in enumerate(instance.sections):
        c_row = db.Section(establishment_id=eid, id=section.id, position=position)
        write_section(session, c_row, section)
        session.add(c_row)
    session.flush()  # sections before their groups, groups before their subgroups
    for position, group in enumerate(instance.groups):
        g_row = db.StudentGroup(establishment_id=eid, id=group.id, position=position)
        write_group(session, g_row, group)
        session.add(g_row)
    session.flush()
    for position, subgroup in enumerate(instance.subgroups):
        u_row = db.Subgroup(establishment_id=eid, id=subgroup.id, position=position)
        write_subgroup(session, u_row, subgroup)
        session.add(u_row)
    for position, subject in enumerate(instance.subjects):
        s_row = db.Subject(establishment_id=eid, id=subject.id, position=position)
        write_subject(session, s_row, subject)
        session.add(s_row)
    session.flush()  # referenced rows exist before the lessons
    for position, lesson in enumerate(instance.lessons):
        l_row = db.Lesson(establishment_id=eid, id=lesson.id, position=position)
        write_lesson(session, l_row, lesson)
        session.add(l_row)
    session.flush()


def next_position(session: Session, cls: Any, establishment_id: uuid.UUID) -> int:
    last = session.scalar(
        select(func.max(cls.position)).where(cls.establishment_id == establishment_id)
    )
    return 0 if last is None else last + 1
