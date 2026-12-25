"""The establishment's data as one solver ``Instance``: read, validate, import, export."""

from typing import Annotated, Any

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.colours import give_colours
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, conflict, unprocessable, validation_items
from app.mapping import (
    clear_instance,
    instance_data,
    is_empty,
    store_instance,
)
from app.routers.deps import EstablishmentDep, SessionDep
from app.schemas import ImportSummary, ValidationReport
from solver.legacy import upgrade
from solver.models import Instance

router = APIRouter(
    prefix="/establishments/{establishment_id}", tags=["instance"], responses=PROBLEM_RESPONSES
)

_MINI_INSTANCE: dict[str, Any] = {
    "grid": {
        "days": ["MON", "TUE"],
        "periods": [
            {"start": "08:30", "end": "10:00", "starts_block": True},
            {"start": "10:15", "end": "11:45"},
        ],
    },
    "teachers": [{"id": "T1", "name": "Mme Ben Salah"}],
    "rooms": [{"id": "R1", "name": "Salle 1", "capacity": 30}],
    "sections": [{"id": "L1", "name": "1re année"}],
    "groups": [{"id": "G1", "name": "Groupe 1", "section_id": "L1", "size": 22}],
    "subjects": [{"id": "MATH", "name": "Mathématiques"}],
    "lessons": [
        {
            "id": "L1",
            "group_id": "G1",
            "subject_id": "MATH",
            "teacher_id": "T1",
            "sessions_per_week": 2,
        }
    ],
}
_BROKEN_INSTANCE = {
    **_MINI_INSTANCE,
    "lessons": [{**_MINI_INSTANCE["lessons"][0], "teacher_id": "T9"}],
}
_INSTANCE_BODY = "An Instance document, as in `data/samples/*.json`."


def _report(data: dict[str, Any]) -> ValidationReport:
    try:
        Instance.model_validate(data)
    except ValidationError as exc:
        return ValidationReport(valid=False, errors=validation_items(exc, data))
    return ValidationReport(valid=True)


@router.get(
    "/instance",
    summary="Get the complete Instance",
    description="The validated solver input. 422 with every problem if the data is not "
    "a valid Instance yet (see `validate`).",
)
def get_instance(establishment: EstablishmentDep, session: SessionDep) -> Instance:
    data = instance_data(session, establishment)
    try:
        return Instance.model_validate(data)
    except ValidationError as exc:
        raise unprocessable(
            "the establishment's data is not a valid instance", validation_items(exc, data)
        ) from exc


@router.post(
    "/validate",
    summary="Validate the data",
    description="Without a body: validates the establishment's stored data. With an "
    "Instance body: validates that document, without storing anything (check a file before "
    "importing it). Invalid data is a normal answer (200, `valid: false`).",
)
def validate(
    establishment: EstablishmentDep,
    session: SessionDep,
    body: Annotated[
        dict[str, Any] | None,
        Body(
            description=_INSTANCE_BODY,
            openapi_examples={
                "stored": {"summary": "Validate the stored data", "value": None},
                "broken": {
                    "summary": "Document with an unknown teacher",
                    "value": _BROKEN_INSTANCE,
                },
            },
        ),
    ] = None,
) -> ValidationReport:
    return _report(upgrade(body)[0] if body is not None else instance_data(session, establishment))


@router.get(
    "/export",
    summary="Export as Instance JSON",
    description="Same format as `data/samples/*.json`. Works on incomplete data too, "
    "as a backup (the result is then not a valid Instance).",
    response_model=dict[str, Any],
)
def export(establishment: EstablishmentDep, session: SessionDep) -> JSONResponse:
    return JSONResponse(
        instance_data(session, establishment),
        headers={"Content-Disposition": f'attachment; filename="{establishment.id}.json"'},
    )


@router.post(
    "/import",
    summary="Import an Instance JSON",
    description="Validates the whole document first (422 with every problem). Refused "
    "with 409 if the establishment already has data, unless `replace=true`. Subjects "
    "already there keep their colour; new ones get the first free colours. A document "
    "written before sections existed is converted: each group without a section gets "
    "its own (listed in `converted_groups`).",
)
def import_instance(
    establishment: EstablishmentDep,
    session: SessionDep,
    body: Annotated[
        dict[str, Any],
        Body(description=_INSTANCE_BODY, openapi_examples={"mini": {"value": _MINI_INSTANCE}}),
    ],
    replace: Annotated[bool, Query(description="Replace the existing data")] = False,
) -> ImportSummary:
    summary = store_document(session, establishment, body, replace)
    session.commit()
    return summary


def store_document(
    session: Session, establishment: db.Establishment, body: dict[str, Any], replace: bool
) -> ImportSummary:
    """The import of ``POST .../import``, not committed (other writes may join it)."""
    body, converted = upgrade(body)
    try:
        instance = Instance.model_validate(body)
    except ValidationError as exc:
        raise unprocessable(
            "the document is not a valid instance", validation_items(exc, body)
        ) from exc
    empty = is_empty(session, establishment.id)
    if not empty and not replace:
        raise conflict("the establishment already has data; use replace=true to replace it")
    # Subjects already there keep their colour; only the new ones get one.
    before = set(
        session.scalars(
            select(db.Subject.id).where(db.Subject.establishment_id == establishment.id)
        )
    )
    if not empty:
        clear_instance(session, establishment.id)
    store_instance(session, establishment, instance)
    give_colours(session, establishment.id, [s.id for s in instance.subjects if s.id not in before])
    return ImportSummary(
        replaced=not empty,
        teachers=len(instance.teachers),
        rooms=len(instance.rooms),
        sections=len(instance.sections),
        groups=len(instance.groups),
        subgroups=len(instance.subgroups),
        subjects=len(instance.subjects),
        lessons=len(instance.lessons),
        converted_groups=converted,
    )
