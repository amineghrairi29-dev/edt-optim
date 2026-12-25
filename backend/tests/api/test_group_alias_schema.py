"""Database rules of the remembered group-name decisions (app.naming)."""

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db


def _establishment(session: Session) -> db.Establishment:
    establishment = db.Establishment(name="Centre")
    session.add(establishment)
    session.flush()
    return establishment


def _alias(establishment: db.Establishment, **values: Any) -> db.GroupAlias:
    row: dict[str, Any] = {
        "establishment_id": establishment.id,
        "key": "k1",
        "kind": db.NamingKind.ALIAS,
        "decision": db.NamingDecision.ACCEPTED,
        "alias_key": "1 fin 24",
        "group_key": "1fin24",
    }
    return db.GroupAlias(**{**row, **values})


def _refused(session: Session, row: db.GroupAlias) -> None:
    # Added inside the savepoint: begin_nested() flushes what is pending before it opens.
    with pytest.raises(IntegrityError), session.begin_nested():
        session.add(row)
        session.flush()


def test_an_alias_and_a_section_are_stored(session: Session) -> None:
    establishment = _establishment(session)
    session.add(_alias(establishment))
    session.add(
        _alias(
            establishment,
            key="k2",
            kind=db.NamingKind.SECTION,
            alias_key=None,
            group_key=None,
            group_keys=["1 fin 21", "1 fin 22"],
            section_name="1 Fin 2x",
        )
    )
    session.flush()
    assert len(session.scalars(select(db.GroupAlias)).all()) == 2


@pytest.mark.parametrize(
    "values",
    [
        {"group_key": None},  # an alias of nothing
        {"group_keys": ["a", "b"]},  # an alias with members
        {
            "kind": db.NamingKind.SECTION,
            "alias_key": None,
            "group_key": None,
            "group_keys": ["1 fin 21"],
            "section_name": "S",
        },  # a section of one group
        {
            "kind": db.NamingKind.SECTION,
            "alias_key": None,
            "group_key": None,
            "group_keys": ["a", "b"],
        },  # an accepted section without a name
    ],
)
def test_the_shape_follows_the_kind(session: Session, values: dict[str, Any]) -> None:
    _refused(session, _alias(_establishment(session), **values))


def test_a_refused_section_needs_no_name(session: Session) -> None:
    establishment = _establishment(session)
    session.add(
        _alias(
            establishment,
            kind=db.NamingKind.SECTION,
            decision=db.NamingDecision.REFUSED,
            alias_key=None,
            group_key=None,
            group_keys=["a", "b"],
        )
    )
    session.flush()


def test_one_row_per_decision_and_establishment(session: Session) -> None:
    establishment = _establishment(session)
    session.add(_alias(establishment))
    session.flush()
    _refused(session, _alias(establishment))
    session.add(_alias(_establishment(session)))  # the same key elsewhere
    session.flush()


def test_decisions_go_with_the_establishment(session: Session) -> None:
    establishment = _establishment(session)
    session.add(_alias(establishment))
    session.flush()
    session.delete(establishment)
    session.flush()
    assert session.scalars(select(db.GroupAlias)).all() == []
