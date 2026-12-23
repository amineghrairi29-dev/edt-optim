"""Conversions between database rows and solver models.

The solver models stay the source of truth: rows are turned into solver models (or into
the raw dict of an ``Instance``) and validated by them. Nothing here re-implements a
business rule.
"""

import uuid
from typing import Any

from pydantic import BaseModel
from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.db import models as db
from app.errors import ApiError, ErrorItem, unprocessable
from solver import models as sm

WEEK = list(sm.Day)

# --- what the database cannot store yet ------------------------------------------------
# Sections, subgroups, session kinds and room kind overrides exist in the solver models
# but not yet in the database (step A1b). Refuse them clearly rather than drop them.

NOT_SUPPORTED_YET = "not_supported_yet"


def _unsupported_in(item: BaseModel) -> list[str]:
    reasons: list[str] = []
    if isinstance(item, sm.Group):
        if item.section_id is not None:
            reasons.append("a group's section")
        if item.size is None:
            reasons.append("a group without a size (subgroups)")
    elif isinstance(item, sm.Subject):
        if item.room_kinds != sm.SubjectRoomKinds():
            reasons.append("a subject's room kinds per session kind")
    elif isinstance(item, sm.Lesson):
        if item.group_id is None:
            reasons.append("a lesson for a section or a subgroup")
        if item.kind is not sm.SessionKind.TD:
            reasons.append(f"session kind {item.kind} (only TD for now)")
        if item.room_kind is not None:
            reasons.append("a lesson's own room kind")
    return reasons


def unsupported(item: BaseModel) -> ApiError | None:
    """A 422 ``not_supported_yet`` error if ``item`` (an entity or a whole Instance) holds
    something the database cannot store yet, else None."""
    items: list[ErrorItem] = []

    def add(entity: str | None, entity_id: str | None, reasons: list[str]) -> None:
        for reason in reasons:
            where = f"{entity} '{entity_id}': " if entity else ""
            items.append(
                ErrorItem(
                    code=NOT_SUPPORTED_YET,
                    message=f"{where}{reason} cannot be saved yet",
                    entity=entity,
                    id=entity_id,
                )
            )

    if isinstance(item, sm.Instance):
        if item.sections:
            add(None, None, ["sections"])
        if item.subgroups:
            add(None, None, ["subgroups"])
        if item.session_room_kinds != sm.SessionRoomKinds():
            add(None, None, ["default room kinds per session kind"])
        entities: list[
            tuple[str, tuple[sm.Group, ...] | tuple[sm.Subject, ...] | tuple[sm.Lesson, ...]]
        ] = [
            ("group", item.groups),
            ("subject", item.subjects),
            ("lesson", item.lessons),
        ]
        for label, rows in entities:
            for row in rows:
                add(label, row.id, _unsupported_in(row))
    else:
        label = type(item).__name__.lower()
        add(label, getattr(item, "id", None), _unsupported_in(item))
    if not items:
        return None
    return unprocessable("; ".join(i.message for i in items), items)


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


def group_data(row: db.StudentGroup) -> dict[str, Any]:
    return {"id": row.id, "name": row.name, "size": row.size, "unavailable": _slots(row.slots)}


def subject_data(row: db.Subject) -> dict[str, Any]:
    return {"id": row.id, "name": row.name, "room_kind": row.room_kind}


def lesson_data(row: db.Lesson) -> dict[str, Any]:
    return {
        "id": row.id,
        "group_id": row.group_id,
        "subject_id": row.subject_id,
        "teacher_id": row.teacher_id,
        "sessions_per_week": row.sessions_per_week,
        "duration": row.duration,
    }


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


def write_group(session: Session, row: db.StudentGroup, group: sm.Group) -> None:
    assert group.size is not None, "refused by unsupported() first"
    row.name, row.size = group.name, group.size
    _replace_slots(
        session, row.slots, [db.GroupSlot(day=s.day, period=s.period) for s in group.unavailable]
    )


def write_subject(_: Session, row: db.Subject, subject: sm.Subject) -> None:
    row.name, row.room_kind = subject.name, subject.room_kind


def write_lesson(_: Session, row: db.Lesson, lesson: sm.Lesson) -> None:
    assert lesson.group_id is not None, "refused by unsupported() first"
    row.group_id, row.subject_id, row.teacher_id = (
        lesson.group_id,
        lesson.subject_id,
        lesson.teacher_id,
    )
    row.sessions_per_week, row.duration = lesson.sessions_per_week, lesson.duration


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
    data["groups"] = [group_data(r) for r in _rows(session, db.StudentGroup, eid)]
    data["subjects"] = [subject_data(r) for r in _rows(session, db.Subject, eid)]
    data["lessons"] = [lesson_data(r) for r in _rows(session, db.Lesson, eid)]
    data["weights"] = dict(establishment.weights)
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
    # Lessons first: they reference teachers, groups and subjects. Slots and periods cascade.
    db.Lesson,
    db.Teacher,
    db.Room,
    db.StudentGroup,
    db.Subject,
    db.TimeGrid,
)
_CASCADED: tuple[type, ...] = (db.TeacherSlot, db.RoomSlot, db.GroupSlot, db.Period)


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
    eid = establishment.id
    write_grid(session, eid, instance.grid)
    establishment.weights = instance.weights.model_dump()
    for position, teacher in enumerate(instance.teachers):
        t_row = db.Teacher(establishment_id=eid, id=teacher.id, position=position)
        write_teacher(session, t_row, teacher)
        session.add(t_row)
    for position, room in enumerate(instance.rooms):
        r_row = db.Room(establishment_id=eid, id=room.id, position=position)
        write_room(session, r_row, room)
        session.add(r_row)
    for position, group in enumerate(instance.groups):
        g_row = db.StudentGroup(establishment_id=eid, id=group.id, position=position)
        write_group(session, g_row, group)
        session.add(g_row)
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
