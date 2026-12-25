"""Terms (semesters): the timetable versions of an establishment belong to one."""

import uuid

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, conflict, not_found
from app.routers.deps import EstablishmentDep, SessionDep
from app.schemas import TermCreate, TermRead, TermUpdate

router = APIRouter(
    prefix="/establishments/{establishment_id}/terms",
    tags=["terms"],
    responses=PROBLEM_RESPONSES,
)


def get_term(session: Session, establishment: db.Establishment, term_id: uuid.UUID) -> db.Term:
    term = session.get(db.Term, term_id)
    if term is None or term.establishment_id != establishment.id:
        raise not_found("term", str(term_id))
    return term


def _label_taken(label: str) -> ApiError:
    message = f"a term is already called '{label}'"
    return conflict(message, [ErrorItem(code="term_label_taken", message=message, entity="term")])


@router.get("", summary="List terms (latest first)")
def list_terms(establishment: EstablishmentDep, session: SessionDep) -> list[TermRead]:
    rows = session.scalars(
        select(db.Term)
        .where(db.Term.establishment_id == establishment.id)
        .order_by(db.Term.starts_on.desc().nulls_last(), db.Term.created_at.desc())
    )
    return [TermRead.model_validate(t) for t in rows]


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a term")
def create_term(body: TermCreate, establishment: EstablishmentDep, session: SessionDep) -> TermRead:
    term = db.Term(establishment_id=establishment.id, label=body.label, starts_on=body.starts_on)
    session.add(term)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _label_taken(body.label) from exc
    return TermRead.model_validate(term)


@router.patch("/{term_id}", summary="Rename a term or change its start")
def update_term(
    term_id: uuid.UUID, body: TermUpdate, establishment: EstablishmentDep, session: SessionDep
) -> TermRead:
    term = get_term(session, establishment, term_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(term, field, value)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _label_taken(term.label) from exc
    return TermRead.model_validate(term)
