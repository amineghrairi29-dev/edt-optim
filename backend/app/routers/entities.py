"""CRUD of the business entities of an establishment.

Bodies and responses are the solver models (``Teacher``, ``Room`` ...). Each entity is
validated by its solver model; references between entities are checked here so the
answer names the missing entity. Rules that need the whole data set (slots inside the
grid, a compatible room exists ...) are reported by ``POST .../validate``.

The business id is the key in the path and cannot be changed through the API (V1).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Body, status
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.colours import give_colours, set_colour, stored_colours
from app.db import models as db
from app.errors import (
    PROBLEM_RESPONSES,
    ErrorItem,
    conflict,
    not_found,
    unprocessable,
    validation_items,
)
from app.export.tiles import TileName
from app.mapping import (
    group_data,
    lesson_data,
    next_position,
    room_data,
    subject_data,
    teacher_data,
    unsupported,
    write_group,
    write_lesson,
    write_room,
    write_subject,
    write_teacher,
)
from app.routers.deps import EstablishmentDep, SessionDep
from app.schemas import (
    GroupUpdate,
    LessonUpdate,
    RoomUpdate,
    SubjectColour,
    SubjectColourUpdate,
    SubjectUpdate,
    TeacherUpdate,
)
from solver import models as sm
from solver.models import IssueCode

router = APIRouter(prefix="/establishments/{establishment_id}", responses=PROBLEM_RESPONSES)


@dataclass(frozen=True)
class _Kind[R: db.BusinessEntity, M: BaseModel]:
    label: str
    orm: type[R]
    model: type[M]
    data: Callable[[R], dict[str, Any]]
    write: Callable[[Session, R, M], None]


TEACHER = _Kind("teacher", db.Teacher, sm.Teacher, teacher_data, write_teacher)
ROOM = _Kind("room", db.Room, sm.Room, room_data, write_room)
GROUP = _Kind("group", db.StudentGroup, sm.Group, group_data, write_group)
SUBJECT = _Kind("subject", db.Subject, sm.Subject, subject_data, write_subject)
LESSON = _Kind("lesson", db.Lesson, sm.Lesson, lesson_data, write_lesson)

# Which lesson column references each kind (for delete checks).
_LESSON_COLUMN: dict[str, Any] = {
    "teacher": db.Lesson.teacher_id,
    "group": db.Lesson.group_id,
    "subject": db.Lesson.subject_id,
}


def _row[R: db.BusinessEntity, M: BaseModel](
    session: Session, kind: _Kind[R, M], establishment: db.Establishment, entity_id: str
) -> R:
    row = session.get(kind.orm, (establishment.id, entity_id))
    if row is None:
        raise not_found(kind.label, entity_id)
    return row


def _list[R: db.BusinessEntity, M: BaseModel](
    session: Session, kind: _Kind[R, M], establishment: db.Establishment
) -> list[M]:
    rows = session.scalars(
        select(kind.orm)
        .where(kind.orm.establishment_id == establishment.id)
        .order_by(kind.orm.position)
    )
    return [kind.model.model_validate(kind.data(r)) for r in rows]


def _check(session: Session, establishment: db.Establishment, item: BaseModel) -> None:
    """Checks the storage needs before writing ``item`` (references, slot kinds)."""
    refused = unsupported(item)
    if refused is not None:
        raise refused
    if isinstance(item, sm.Teacher):
        both = item.avoid & item.unavailable
        if both:
            # One row per slot in teacher_slot: the database cannot store both kinds.
            # The same rule (and message) as Instance, raised early.
            listed = ", ".join(
                f"{s.day} period {s.period}"
                for s in sorted(both, key=lambda s: (list(sm.Day).index(s.day), s.period))
            )
            message = f"teacher '{item.id}': slots both avoided and unavailable: {listed}"
            raise unprocessable(
                message,
                [
                    ErrorItem(
                        code=IssueCode.AVOID_UNAVAILABLE_OVERLAP.value,
                        message=message,
                        entity="teacher",
                        id=item.id,
                    )
                ],
            )
    if isinstance(item, sm.Lesson):
        missing = [
            ErrorItem(
                code=code.value,
                message=f"lesson '{item.id}': unknown {label} '{ref}'",
                entity="lesson",
                id=item.id,
            )
            for code, label, orm, ref in (
                (IssueCode.UNKNOWN_GROUP, "group", db.StudentGroup, item.group_id or ""),
                (IssueCode.UNKNOWN_SUBJECT, "subject", db.Subject, item.subject_id),
                (IssueCode.UNKNOWN_TEACHER, "teacher", db.Teacher, item.teacher_id),
            )
            if session.get(orm, (establishment.id, ref)) is None
        ]
        if missing:
            raise unprocessable("; ".join(m.message for m in missing), missing)


def _create[R: db.BusinessEntity, M: BaseModel](
    session: Session, kind: _Kind[R, M], establishment: db.Establishment, item: M
) -> M:
    entity_id: str = getattr(item, "id")  # noqa: B009 (every entity model has an id)
    if session.get(kind.orm, (establishment.id, entity_id)) is not None:
        message = f"{kind.label} '{entity_id}' already exists"
        raise conflict(
            message,
            [
                ErrorItem(
                    code=IssueCode.DUPLICATE_ID.value,
                    message=message,
                    entity=kind.label,
                    id=entity_id,
                )
            ],
        )
    _check(session, establishment, item)
    row = kind.orm()
    row.establishment_id = establishment.id
    row.id = entity_id
    row.position = next_position(session, kind.orm, establishment.id)
    kind.write(session, row, item)
    session.add(row)
    if isinstance(item, sm.Subject):
        give_colours(session, establishment.id, [entity_id])  # the first free colour
    session.commit()
    return item


def _update[R: db.BusinessEntity, M: BaseModel](
    session: Session,
    kind: _Kind[R, M],
    establishment: db.Establishment,
    entity_id: str,
    changes: dict[str, Any],
) -> M:
    row = _row(session, kind, establishment, entity_id)
    merged = {**kind.data(row), **changes}
    try:
        item = kind.model.model_validate(merged)
    except ValidationError as exc:
        raise unprocessable(f"invalid {kind.label}", validation_items(exc)) from exc
    _check(session, establishment, item)
    kind.write(session, row, item)
    session.commit()
    return item


def _delete[R: db.BusinessEntity, M: BaseModel](
    session: Session, kind: _Kind[R, M], establishment: db.Establishment, entity_id: str
) -> None:
    row = _row(session, kind, establishment, entity_id)
    column = _LESSON_COLUMN.get(kind.label)
    if column is not None:
        users = list(
            session.scalars(
                select(db.Lesson.id)
                .where(db.Lesson.establishment_id == establishment.id, column == entity_id)
                .order_by(db.Lesson.position)
            )
        )
        if users:
            message = f"{kind.label} '{entity_id}' is used by lessons {', '.join(users)}"
            raise conflict(
                message,
                [ErrorItem(code="in_use", message=message, entity=kind.label, id=entity_id)],
            )
    session.delete(row)
    session.commit()


def _example(value: dict[str, Any]) -> Any:
    return Body(openapi_examples={"example": {"value": value}})


# --- teachers --------------------------------------------------------------------------

_TEACHER_EXAMPLE = {
    "id": "T1",
    "name": "Mme Ben Salah",
    "unavailable": [{"day": "FRI", "period": 2}, {"day": "FRI", "period": 3}],
    "avoid": [{"day": "MON", "period": 0}],
}


@router.get("/teachers", tags=["teachers"], summary="List teachers")
def list_teachers(establishment: EstablishmentDep, session: SessionDep) -> list[sm.Teacher]:
    return _list(session, TEACHER, establishment)


@router.post(
    "/teachers", status_code=status.HTTP_201_CREATED, tags=["teachers"], summary="Create a teacher"
)
def create_teacher(
    body: Annotated[sm.Teacher, _example(_TEACHER_EXAMPLE)],
    establishment: EstablishmentDep,
    session: SessionDep,
) -> sm.Teacher:
    return _create(session, TEACHER, establishment, body)


@router.get("/teachers/{teacher_id}", tags=["teachers"], summary="Get a teacher")
def get_teacher(
    teacher_id: str, establishment: EstablishmentDep, session: SessionDep
) -> sm.Teacher:
    return TEACHER.model.model_validate(
        TEACHER.data(_row(session, TEACHER, establishment, teacher_id))
    )


@router.patch("/teachers/{teacher_id}", tags=["teachers"], summary="Update a teacher")
def update_teacher(
    teacher_id: str, body: TeacherUpdate, establishment: EstablishmentDep, session: SessionDep
) -> sm.Teacher:
    return _update(session, TEACHER, establishment, teacher_id, body.changes())


@router.delete(
    "/teachers/{teacher_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["teachers"],
    summary="Delete a teacher (refused while used by a lesson)",
)
def delete_teacher(teacher_id: str, establishment: EstablishmentDep, session: SessionDep) -> None:
    _delete(session, TEACHER, establishment, teacher_id)


# --- rooms -----------------------------------------------------------------------------

_ROOM_EXAMPLE = {"id": "LAB", "name": "Labo info", "capacity": 24, "kind": "lab_info"}


@router.get("/rooms", tags=["rooms"], summary="List rooms")
def list_rooms(establishment: EstablishmentDep, session: SessionDep) -> list[sm.Room]:
    return _list(session, ROOM, establishment)


@router.post("/rooms", status_code=status.HTTP_201_CREATED, tags=["rooms"], summary="Create a room")
def create_room(
    body: Annotated[sm.Room, _example(_ROOM_EXAMPLE)],
    establishment: EstablishmentDep,
    session: SessionDep,
) -> sm.Room:
    return _create(session, ROOM, establishment, body)


@router.get("/rooms/{room_id}", tags=["rooms"], summary="Get a room")
def get_room(room_id: str, establishment: EstablishmentDep, session: SessionDep) -> sm.Room:
    return ROOM.model.model_validate(ROOM.data(_row(session, ROOM, establishment, room_id)))


@router.patch("/rooms/{room_id}", tags=["rooms"], summary="Update a room")
def update_room(
    room_id: str, body: RoomUpdate, establishment: EstablishmentDep, session: SessionDep
) -> sm.Room:
    return _update(session, ROOM, establishment, room_id, body.changes())


@router.delete(
    "/rooms/{room_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["rooms"],
    summary="Delete a room",
)
def delete_room(room_id: str, establishment: EstablishmentDep, session: SessionDep) -> None:
    _delete(session, ROOM, establishment, room_id)


# --- groups ----------------------------------------------------------------------------

_GROUP_EXAMPLE = {"id": "G1", "name": "Développement web 1", "size": 22}


@router.get("/groups", tags=["groups"], summary="List groups")
def list_groups(establishment: EstablishmentDep, session: SessionDep) -> list[sm.Group]:
    return _list(session, GROUP, establishment)


@router.post(
    "/groups", status_code=status.HTTP_201_CREATED, tags=["groups"], summary="Create a group"
)
def create_group(
    body: Annotated[sm.Group, _example(_GROUP_EXAMPLE)],
    establishment: EstablishmentDep,
    session: SessionDep,
) -> sm.Group:
    return _create(session, GROUP, establishment, body)


@router.get("/groups/{group_id}", tags=["groups"], summary="Get a group")
def get_group(group_id: str, establishment: EstablishmentDep, session: SessionDep) -> sm.Group:
    return GROUP.model.model_validate(GROUP.data(_row(session, GROUP, establishment, group_id)))


@router.patch("/groups/{group_id}", tags=["groups"], summary="Update a group")
def update_group(
    group_id: str, body: GroupUpdate, establishment: EstablishmentDep, session: SessionDep
) -> sm.Group:
    return _update(session, GROUP, establishment, group_id, body.changes())


@router.delete(
    "/groups/{group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["groups"],
    summary="Delete a group (refused while used by a lesson)",
)
def delete_group(group_id: str, establishment: EstablishmentDep, session: SessionDep) -> None:
    _delete(session, GROUP, establishment, group_id)


# --- subjects --------------------------------------------------------------------------

_SUBJECT_EXAMPLE = {"id": "INFO", "name": "Informatique", "room_kind": "lab_info"}


@router.get("/subjects", tags=["subjects"], summary="List subjects")
def list_subjects(establishment: EstablishmentDep, session: SessionDep) -> list[sm.Subject]:
    return _list(session, SUBJECT, establishment)


@router.post(
    "/subjects", status_code=status.HTTP_201_CREATED, tags=["subjects"], summary="Create a subject"
)
def create_subject(
    body: Annotated[sm.Subject, _example(_SUBJECT_EXAMPLE)],
    establishment: EstablishmentDep,
    session: SessionDep,
) -> sm.Subject:
    return _create(session, SUBJECT, establishment, body)


@router.get("/subjects/{subject_id}", tags=["subjects"], summary="Get a subject")
def get_subject(
    subject_id: str, establishment: EstablishmentDep, session: SessionDep
) -> sm.Subject:
    return SUBJECT.model.model_validate(
        SUBJECT.data(_row(session, SUBJECT, establishment, subject_id))
    )


@router.patch("/subjects/{subject_id}", tags=["subjects"], summary="Update a subject")
def update_subject(
    subject_id: str, body: SubjectUpdate, establishment: EstablishmentDep, session: SessionDep
) -> sm.Subject:
    return _update(session, SUBJECT, establishment, subject_id, body.changes())


@router.delete(
    "/subjects/{subject_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["subjects"],
    summary="Delete a subject (refused while used by a lesson)",
)
def delete_subject(subject_id: str, establishment: EstablishmentDep, session: SessionDep) -> None:
    _delete(session, SUBJECT, establishment, subject_id)


@router.get(
    "/subject-colours",
    tags=["subjects"],
    summary="Colours of the subjects",
    description="Tile colour of each subject, by id (UI side, never part of the Instance). "
    "A subject gets the first free colour of the establishment when it is created or "
    "imported, then keeps it until it is changed here. Deleted subjects keep theirs, for the "
    "past timetables that still show them.",
)
def list_subject_colours(
    establishment: EstablishmentDep, session: SessionDep
) -> dict[str, TileName]:
    return stored_colours(session, establishment.id)


@router.put(
    "/subjects/{subject_id}/colour",
    tags=["subjects"],
    summary="Choose the colour of a subject",
    description="Any of the ten colours, even one already used by another subject.",
)
def put_subject_colour(
    subject_id: str,
    body: SubjectColourUpdate,
    establishment: EstablishmentDep,
    session: SessionDep,
) -> SubjectColour:
    _row(session, SUBJECT, establishment, subject_id)
    set_colour(session, establishment.id, subject_id, body.colour)
    session.commit()
    return SubjectColour(subject_id=subject_id, colour=body.colour)


# --- lessons ---------------------------------------------------------------------------

_LESSON_EXAMPLE = {
    "id": "L3",
    "group_id": "G1",
    "subject_id": "INFO",
    "teacher_id": "T3",
    "sessions_per_week": 2,
    "duration": 2,
}


@router.get("/lessons", tags=["lessons"], summary="List lessons")
def list_lessons(establishment: EstablishmentDep, session: SessionDep) -> list[sm.Lesson]:
    return _list(session, LESSON, establishment)


@router.post(
    "/lessons", status_code=status.HTTP_201_CREATED, tags=["lessons"], summary="Create a lesson"
)
def create_lesson(
    body: Annotated[sm.Lesson, _example(_LESSON_EXAMPLE)],
    establishment: EstablishmentDep,
    session: SessionDep,
) -> sm.Lesson:
    return _create(session, LESSON, establishment, body)


@router.get("/lessons/{lesson_id}", tags=["lessons"], summary="Get a lesson")
def get_lesson(lesson_id: str, establishment: EstablishmentDep, session: SessionDep) -> sm.Lesson:
    return LESSON.model.model_validate(LESSON.data(_row(session, LESSON, establishment, lesson_id)))


@router.patch("/lessons/{lesson_id}", tags=["lessons"], summary="Update a lesson")
def update_lesson(
    lesson_id: str, body: LessonUpdate, establishment: EstablishmentDep, session: SessionDep
) -> sm.Lesson:
    return _update(session, LESSON, establishment, lesson_id, body.changes())


@router.delete(
    "/lessons/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["lessons"],
    summary="Delete a lesson",
)
def delete_lesson(lesson_id: str, establishment: EstablishmentDep, session: SessionDep) -> None:
    _delete(session, LESSON, establishment, lesson_id)
