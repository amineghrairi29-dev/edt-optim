"""Shared route dependencies."""

import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db import models as db
from app.db.session import get_session
from app.errors import not_found

SessionDep = Annotated[Session, Depends(get_session)]


def get_establishment(establishment_id: uuid.UUID, session: SessionDep) -> db.Establishment:
    establishment = session.get(db.Establishment, establishment_id)
    if establishment is None:
        raise not_found("establishment", str(establishment_id))
    return establishment


EstablishmentDep = Annotated[db.Establishment, Depends(get_establishment)]
