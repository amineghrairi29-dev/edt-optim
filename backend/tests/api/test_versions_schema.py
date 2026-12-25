"""Database rules of timetable versions: one published version per term, numbers unique."""

import uuid
from datetime import date

import pytest
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db


def _term(session: Session) -> db.Term:
    establishment = db.Establishment(name="Centre")
    session.add(establishment)
    session.flush()
    term = db.Term(establishment_id=establishment.id, label="S1")
    session.add(term)
    session.flush()
    return term


def _version(term: db.Term, number: int, status: db.VersionStatus) -> db.TimetableVersion:
    return db.TimetableVersion(
        id=uuid.uuid4(),
        establishment_id=term.establishment_id,
        term_id=term.id,
        number=number,
        status=status,
        instance_snapshot={},
        score={},
        published_at=None if status is db.VersionStatus.DRAFT else func.now(),
    )


def test_one_published_version_per_term(session: Session) -> None:
    term = _term(session)
    session.add_all(
        [
            _version(term, 1, db.VersionStatus.ARCHIVED),
            _version(term, 2, db.VersionStatus.PUBLISHED),
            _version(term, 3, db.VersionStatus.DRAFT),
            _version(term, 4, db.VersionStatus.DRAFT),
        ]
    )
    session.flush()
    session.add(_version(term, 5, db.VersionStatus.PUBLISHED))
    with pytest.raises(IntegrityError, match="uq_timetable_version_one_published"):
        session.flush()


def test_version_numbers_are_unique_in_a_term(session: Session) -> None:
    term = _term(session)
    session.add(_version(term, 1, db.VersionStatus.DRAFT))
    session.flush()
    session.add(_version(term, 1, db.VersionStatus.DRAFT))
    with pytest.raises(IntegrityError, match="uq_timetable_version_number"):
        session.flush()


def test_a_published_version_has_a_publication_date(session: Session) -> None:
    term = _term(session)
    version = _version(term, 1, db.VersionStatus.PUBLISHED)
    version.published_at = None
    session.add(version)
    with pytest.raises(IntegrityError, match="published_at"):
        session.flush()


def test_a_term_ends_after_it_starts(session: Session) -> None:
    term = _term(session)
    term.starts_on = date(2026, 9, 14)
    term.ends_on = date(2026, 9, 14)
    with pytest.raises(IntegrityError, match="ck_term_ends_after_start"):
        session.flush()


def test_holiday_weeks_are_stored(session: Session) -> None:
    term = _term(session)
    session.refresh(term)
    assert term.holiday_weeks == []
    term.holiday_weeks = [date(2026, 10, 26)]
    session.flush()
    session.refresh(term)
    assert term.holiday_weeks == [date(2026, 10, 26)]


def test_one_public_link_per_establishment_and_tokens_unique(session: Session) -> None:
    first, second = _term(session).establishment_id, _term(session).establishment_id
    session.add(db.PublicLink(establishment_id=first, token="t" * 43))
    session.flush()
    session.add(db.PublicLink(establishment_id=second, token="t" * 43))
    with pytest.raises(IntegrityError, match="uq_public_link_token"):
        session.flush()
