"""Establishments, and the per-establishment settings: time grid and weights."""

from typing import Annotated

from fastapi import APIRouter, Body, status
from sqlalchemy import select

from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError
from app.mapping import grid_data, write_grid
from app.routers.deps import EstablishmentDep, SessionDep
from app.schemas import EstablishmentCreate, EstablishmentRead, EstablishmentUpdate
from solver.models import TimeGrid, Weights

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


@router.post("", status_code=status.HTTP_201_CREATED, tags=["establishments"], summary="Create")
def create_establishment(body: EstablishmentCreate, session: SessionDep) -> EstablishmentRead:
    establishment = db.Establishment(name=body.name, weights={})
    session.add(establishment)
    session.commit()
    return EstablishmentRead.model_validate(establishment)


@router.get("", tags=["establishments"], summary="List")
def list_establishments(session: SessionDep) -> list[EstablishmentRead]:
    rows = session.scalars(select(db.Establishment).order_by(db.Establishment.created_at))
    return [EstablishmentRead.model_validate(r) for r in rows]


@router.get("/{establishment_id}", tags=["establishments"], summary="Get")
def get_establishment(establishment: EstablishmentDep) -> EstablishmentRead:
    return EstablishmentRead.model_validate(establishment)


@router.patch("/{establishment_id}", tags=["establishments"], summary="Update")
def update_establishment(
    body: EstablishmentUpdate, establishment: EstablishmentDep, session: SessionDep
) -> EstablishmentRead:
    if body.name is not None:
        establishment.name = body.name
    session.commit()
    return EstablishmentRead.model_validate(establishment)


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
