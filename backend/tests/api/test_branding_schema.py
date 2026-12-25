"""Database rules of the charter: colours stored as #RRGGBB, gone with the establishment."""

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


def _branding(
    establishment: db.Establishment, primary: str = "#0069B4"
) -> db.EstablishmentBranding:
    return db.EstablishmentBranding(
        establishment_id=establishment.id,
        primary_color=primary,
        secondary_color="#33AACF",
        accent_color="#F09028",
        font_heading="poppins-tajawal",
        font_text="montserrat-alexandria",
    )


@pytest.mark.parametrize("bad", ["#0069b4", "0069B4", "#0069B", "red"])
def test_colours_are_stored_as_upper_case_hex(session: Session, bad: str) -> None:
    establishment = _establishment(session)
    session.add(_branding(establishment, primary=bad))
    with pytest.raises(IntegrityError), session.begin_nested():
        session.flush()


def test_charter_and_logo_go_with_the_establishment(session: Session) -> None:
    establishment = _establishment(session)
    session.add(_branding(establishment))
    session.add(
        db.EstablishmentLogo(
            establishment_id=establishment.id, content=b"png", sha256="0" * 64, width=10, height=10
        )
    )
    session.flush()
    session.delete(establishment)
    session.flush()
    session.expire_all()
    assert session.scalars(select(db.EstablishmentBranding)).all() == []
    assert session.scalars(select(db.EstablishmentLogo)).all() == []


def test_logo_size_is_bounded(session: Session) -> None:
    establishment = _establishment(session)
    session.add(
        db.EstablishmentLogo(
            establishment_id=establishment.id, content=b"png", sha256="0" * 64, width=2000, height=1
        )
    )
    with pytest.raises(IntegrityError), session.begin_nested():
        session.flush()
