"""Stored subject colours: given once, when a subject appears, then changed only by hand.

The rule that picks a colour is ``app.export.tiles.complete_colours`` (shared with the
exports and the web interface): the first colour no current subject uses, the least used
one beyond ten.
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as db
from app.export.tiles import TileName, complete_colours


def stored_colours(session: Session, establishment_id: uuid.UUID) -> dict[str, TileName]:
    """Every stored colour of the establishment, deleted subjects included (past runs)."""
    rows = session.scalars(
        select(db.SubjectColour).where(db.SubjectColour.establishment_id == establishment_id)
    )
    return {r.subject_id: r.colour for r in rows}


def give_colours(session: Session, establishment_id: uuid.UUID, new: Iterable[str]) -> None:
    """Give a colour to the ``new`` subjects (already written), and to any current subject
    without one. The colours of the other subjects are never changed."""
    session.flush()
    fresh = set(new)
    current = list(
        session.scalars(
            select(db.Subject.id)
            .where(db.Subject.establishment_id == establishment_id)
            .order_by(db.Subject.position)
        )
    )
    rows = {
        r.subject_id: r
        for r in session.scalars(
            select(db.SubjectColour).where(db.SubjectColour.establishment_id == establishment_id)
        )
    }
    kept = {sid: rows[sid].colour for sid in current if sid in rows and sid not in fresh}
    for sid, colour in complete_colours(current, kept).items():
        if sid in kept:
            continue
        row = rows.get(sid)
        if row is None:
            session.add(
                db.SubjectColour(establishment_id=establishment_id, subject_id=sid, colour=colour)
            )
        else:  # a deleted subject's colour, its id now reused: a new subject, a new colour
            row.colour = colour
    session.flush()


def set_colour(
    session: Session, establishment_id: uuid.UUID, subject_id: str, colour: TileName
) -> None:
    row = session.get(db.SubjectColour, (establishment_id, subject_id))
    if row is None:
        session.add(
            db.SubjectColour(
                establishment_id=establishment_id, subject_id=subject_id, colour=colour
            )
        )
    else:
        row.colour = colour
    session.flush()
