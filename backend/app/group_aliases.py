"""Group-name decisions remembered per establishment (table ``group_alias``).

Names are stored as keys (app.naming.names.key): a decision holds for every spelling of
the same name. One row per decision, found by a digest of its content: deciding again
updates the row (accepted <-> refused), the latest decision wins.
"""

import hashlib
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import models as db
from app.excel.naming import NamingChoices
from app.naming.groups import Memory
from app.naming.names import key


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def alias_digest(alias_key: str, group_key: str) -> str:
    return _digest("alias", alias_key, group_key)


def section_digest(group_keys: list[str]) -> str:
    return _digest("section", *group_keys)


def load_memory(session: Session, establishment_id: uuid.UUID) -> Memory:
    aliases: dict[str, str] = {}
    refused_aliases: set[tuple[str, str]] = set()
    sections: dict[frozenset[str], str] = {}
    refused_sections: set[frozenset[str]] = set()
    rows = session.scalars(
        select(db.GroupAlias)
        .where(db.GroupAlias.establishment_id == establishment_id)
        .order_by(db.GroupAlias.created_at)
    )
    for row in rows:
        accepted = row.decision is db.NamingDecision.ACCEPTED
        if row.kind is db.NamingKind.ALIAS:
            assert row.alias_key is not None and row.group_key is not None
            if accepted:
                aliases[row.alias_key] = row.group_key
            else:
                refused_aliases.add((row.alias_key, row.group_key))
        else:
            keys = frozenset(row.group_keys or ())
            if accepted and row.section_name is not None:
                sections[keys] = row.section_name
            else:
                refused_sections.add(keys)
    return Memory(aliases, frozenset(refused_aliases), sections, frozenset(refused_sections))


def _upsert(
    session: Session,
    establishment_id: uuid.UUID,
    digest: str,
    user_id: uuid.UUID | None,
    **values: object,
) -> None:
    row = session.scalar(
        select(db.GroupAlias).where(
            db.GroupAlias.establishment_id == establishment_id, db.GroupAlias.key == digest
        )
    )
    if row is None:
        row = db.GroupAlias(establishment_id=establishment_id, key=digest)
        session.add(row)
    for name, value in values.items():
        setattr(row, name, value)
    row.decided_by = user_id


def remember(
    session: Session,
    establishment_id: uuid.UUID,
    user_id: uuid.UUID | None,
    choices: NamingChoices,
) -> None:
    """Stores the decisions of an import (not committed: in the import's transaction)."""
    for choice, decision in (
        *((c, db.NamingDecision.ACCEPTED) for c in choices.aliases),
        *((c, db.NamingDecision.REFUSED) for c in choices.refused_aliases),
    ):
        alias_key, group_key = key(choice.spelling), key(choice.group_id)
        digest = alias_digest(alias_key, group_key)
        if decision is db.NamingDecision.ACCEPTED:
            # A spelling means one group: an earlier group for it is forgotten.
            session.execute(
                delete(db.GroupAlias).where(
                    db.GroupAlias.establishment_id == establishment_id,
                    db.GroupAlias.kind == db.NamingKind.ALIAS,
                    db.GroupAlias.decision == db.NamingDecision.ACCEPTED,
                    db.GroupAlias.alias_key == alias_key,
                    db.GroupAlias.key != digest,
                )
            )
        _upsert(
            session,
            establishment_id,
            digest,
            user_id,
            kind=db.NamingKind.ALIAS,
            decision=decision,
            alias_key=alias_key,
            group_key=group_key,
        )
    sections: list[tuple[list[str], str | None]] = [
        (list(s.groups), s.name) for s in choices.sections
    ]
    sections += [(groups, None) for groups in choices.refused_sections]
    for groups, name in sections:
        keys = sorted({key(g) for g in groups})
        if len(keys) < 2:
            continue
        _upsert(
            session,
            establishment_id,
            section_digest(keys),
            user_id,
            kind=db.NamingKind.SECTION,
            decision=db.NamingDecision.ACCEPTED if name else db.NamingDecision.REFUSED,
            group_keys=keys,
            section_name=name,
        )
