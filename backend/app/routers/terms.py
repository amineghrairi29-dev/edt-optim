"""Terms (semesters): the timetable versions of an establishment belong to one."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, conflict, not_found, unprocessable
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


def check_calendar(starts_on: date | None, ends_on: date | None, holidays: list[date]) -> None:
    """The end after the start; holiday weeks inside the term (both dates needed)."""
    items: list[ErrorItem] = []
    if starts_on and ends_on and ends_on <= starts_on:
        items.append(
            ErrorItem(
                code="term_ends_before_start",
                message="a term ends after it starts",
                loc=["body", "ends_on"],
            )
        )
    if holidays:
        if starts_on is None or ends_on is None:
            items.append(
                ErrorItem(
                    code="holidays_need_dates",
                    message="holiday weeks need the term's start and end",
                    loc=["body", "holiday_weeks"],
                )
            )
        else:
            first = starts_on - timedelta(days=starts_on.weekday())
            for i, monday in enumerate(holidays):
                if not first <= monday <= ends_on:
                    items.append(
                        ErrorItem(
                            code="holiday_outside_term",
                            message=f"the week of {monday} is outside the term",
                            loc=["body", "holiday_weeks", i],
                        )
                    )
    if items:
        raise unprocessable("the term's calendar is not valid", items)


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
    check_calendar(body.starts_on, body.ends_on, body.holiday_weeks)
    term = db.Term(establishment_id=establishment.id, **body.model_dump())
    session.add(term)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _label_taken(body.label) from exc
    return TermRead.model_validate(term)


@router.patch("/{term_id}", summary="Rename a term or change its calendar")
def update_term(
    term_id: uuid.UUID, body: TermUpdate, establishment: EstablishmentDep, session: SessionDep
) -> TermRead:
    term = get_term(session, establishment, term_id)
    changes = body.model_dump(exclude_unset=True)
    merged = {
        f: changes.get(f, getattr(term, f)) for f in ("starts_on", "ends_on", "holiday_weeks")
    }
    check_calendar(merged["starts_on"], merged["ends_on"], merged["holiday_weeks"])
    for field, value in changes.items():
        setattr(term, field, value)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _label_taken(term.label) from exc
    return TermRead.model_validate(term)
