"""Establishments, and the per-establishment settings: time grid and weights."""

from typing import Annotated

from fastapi import APIRouter, Body, status
from sqlalchemy import select

from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, forbidden
from app.mapping import grid_data, semester_json, write_grid
from app.routers.deps import CurrentUserDep, EstablishmentDep, MembershipDep, SessionDep
from app.schemas import (
    EstablishmentCreate,
    EstablishmentRead,
    EstablishmentUpdate,
    SemesterSettings,
)
from solver.models import Semester, SessionRoomKinds, TimeGrid, Weights

router = APIRouter(prefix="/establishments", responses=PROBLEM_RESPONSES)

_GRID_EXAMPLE = {
    "days": ["MON", "TUE", "WED", "THU", "FRI", "SAT"],
    "periods": [
        {"start": "08:30", "end": "10:00", "starts_block": True},
        {"start": "10:15", "end": "11:45"},
        {"start": "14:00", "end": "15:30", "starts_block": True},
        {"start": "15:45", "end": "17:15"},
    ],
}


def _read(establishment: db.Establishment, role: db.Role) -> EstablishmentRead:
    return EstablishmentRead(
        id=establishment.id,
        name=establishment.name,
        created_at=establishment.created_at,
        updated_at=establishment.updated_at,
        role=role,
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    tags=["establishments"],
    summary="Create (superadmins only)",
    description="An establishment is a client: only a superadmin creates one (403 "
    "`superadmin_required`). The creator becomes its first admin.",
)
def create_establishment(
    body: EstablishmentCreate, user: CurrentUserDep, session: SessionDep
) -> EstablishmentRead:
    if not user.is_superadmin:
        raise forbidden("superadmin_required", "only a superadmin creates establishments")
    establishment = db.Establishment(name=body.name, weights={})
    session.add(establishment)
    session.flush()
    session.add(
        db.Membership(user_id=user.id, establishment_id=establishment.id, role=db.Role.ADMIN)
    )
    session.commit()
    return _read(establishment, db.Role.ADMIN)


@router.get("", tags=["establishments"], summary="List mine")
def list_establishments(user: CurrentUserDep, session: SessionDep) -> list[EstablishmentRead]:
    rows = session.execute(
        select(db.Establishment, db.Membership.role)
        .join(db.Membership, db.Membership.establishment_id == db.Establishment.id)
        .where(db.Membership.user_id == user.id)
        .order_by(db.Establishment.created_at)
    )
    return [_read(e, role) for e, role in rows]


@router.get("/{establishment_id}", tags=["establishments"], summary="Get")
def get_establishment(
    establishment: EstablishmentDep, membership: MembershipDep
) -> EstablishmentRead:
    return _read(establishment, membership.role)


@router.patch("/{establishment_id}", tags=["establishments"], summary="Update")
def update_establishment(
    body: EstablishmentUpdate,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> EstablishmentRead:
    if body.name is not None:
        establishment.name = body.name
    session.commit()
    return _read(establishment, membership.role)


@router.delete(
    "/{establishment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["establishments"],
    summary="Delete with all its data",
)
def delete_establishment(establishment: EstablishmentDep, session: SessionDep) -> None:
    session.delete(establishment)
    session.commit()


@router.get("/{establishment_id}/grid", tags=["settings"], summary="Get the time grid")
def get_grid(establishment: EstablishmentDep, session: SessionDep) -> TimeGrid:
    grid = session.get(db.TimeGrid, establishment.id)
    if grid is None:
        raise ApiError(404, "not-found", "Not found", "the establishment has no time grid yet")
    return TimeGrid.model_validate(grid_data(grid))


@router.put(
    "/{establishment_id}/grid",
    tags=["settings"],
    summary="Replace the time grid",
    description="Slots of resources are not checked against the new grid here: "
    "`POST .../validate` reports those outside it.",
)
def put_grid(
    establishment: EstablishmentDep,
    session: SessionDep,
    grid: Annotated[TimeGrid, Body(openapi_examples={"centre": {"value": _GRID_EXAMPLE}})],
) -> TimeGrid:
    write_grid(session, establishment.id, grid)
    session.commit()
    return grid


@router.get("/{establishment_id}/weights", tags=["settings"], summary="Get the soft weights")
def get_weights(establishment: EstablishmentDep) -> Weights:
    return Weights.model_validate(establishment.weights)


@router.put("/{establishment_id}/weights", tags=["settings"], summary="Replace the weights")
def put_weights(weights: Weights, establishment: EstablishmentDep, session: SessionDep) -> Weights:
    establishment.weights = weights.model_dump()
    session.commit()
    return weights


@router.get(
    "/{establishment_id}/semester",
    tags=["settings"],
    summary="Get the semester: rhythm table and first day",
)
def get_semester(establishment: EstablishmentDep) -> SemesterSettings:
    return SemesterSettings.model_validate(
        (establishment.semester or {}) | {"start": establishment.semester_start}
    )


@router.put(
    "/{establishment_id}/semester",
    tags=["settings"],
    summary="Replace the semester: rhythm table and first day",
    description="The rhythm table turns the semester volume of a lesson (in hours) into "
    "sessions: weekly ones and fortnightly ones (held on week A or week B). A volume the "
    "table does not hold is reported by the validation, lesson by lesson.",
)
def put_semester(
    settings: SemesterSettings, establishment: EstablishmentDep, session: SessionDep
) -> SemesterSettings:
    establishment.semester = semester_json(
        Semester.model_validate(settings.model_dump(exclude={"start"}))
    )
    establishment.semester_start = settings.start
    session.commit()
    return settings


@router.get(
    "/{establishment_id}/session-room-kinds",
    tags=["settings"],
    summary="Get the default room kind of each session kind",
)
def get_session_room_kinds(establishment: EstablishmentDep) -> SessionRoomKinds:
    return SessionRoomKinds.model_validate(establishment.session_room_kinds)


@router.put(
    "/{establishment_id}/session-room-kinds",
    tags=["settings"],
    summary="Replace the default room kind of each session kind",
    description="Used by the lessons whose subject names no room kind for their session "
    "kind (and that have no room kind of their own).",
)
def put_session_room_kinds(
    kinds: SessionRoomKinds, establishment: EstablishmentDep, session: SessionDep
) -> SessionRoomKinds:
    establishment.session_room_kinds = kinds.model_dump()
    session.commit()
    return kinds
