"""Excel exchange: template, export, and a preview of an import (nothing is written).

The import itself is confirmed with ``POST .../excel/import``: the Instance of the preview
and the group-name decisions, remembered for the next imports. The Instance is written by
the same path as ``POST .../import``.
"""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from starlette.datastructures import UploadFile

from app.db import models as db
from app.errors import (
    PROBLEM_RESPONSES,
    ApiError,
    ErrorItem,
    Problem,
    not_found,
    unprocessable,
)
from app.excel import reader, writer
from app.excel.naming import NamingChoices
from app.excel.reader import ExcelPreview
from app.excel.upload import MAX_BYTES, RejectedFileError, check_file, too_large
from app.group_aliases import load_memory, remember
from app.mapping import instance_data
from app.routers.deps import (
    AdminEstablishmentDep,
    CurrentUserDep,
    EstablishmentDep,
    SessionDep,
    current_user,
)
from app.routers.instance import store_document
from app.schemas import ImportSummary

router = APIRouter(tags=["excel"], responses=PROBLEM_RESPONSES)

# Room for the multipart envelope around the file.
_MAX_BODY = MAX_BYTES + 64 * 1024

_XLSX_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {writer.XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        "description": "An .xlsx workbook",
    }
}
_UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {"type": "string", "format": "binary"},
                        "naming": {
                            "type": "string",
                            "description": "Group-name decisions (NamingChoices, as JSON). "
                            "Left out: the decisions remembered for the establishment.",
                        },
                    },
                }
            }
        },
    }
}
_REJECTED: dict[int | str, dict[str, Any]] = {
    411: {"model": Problem, "description": "Content-Length missing"},
    413: {"model": Problem, "description": "File too large"},
    415: {"model": Problem, "description": "Not an .xlsx workbook"},
}


def _xlsx(content: bytes, filename: str) -> Response:
    return Response(
        content,
        media_type=writer.XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _rejected(exc: RejectedFileError) -> ApiError:
    titles = {413: "Content too large", 415: "Unsupported media type"}
    return ApiError(
        exc.status,
        "invalid-file",
        titles.get(exc.status, "Invalid file"),
        exc.message,
        [ErrorItem(code=exc.code, message=exc.message)],
    )


@router.get(
    "/excel/template",
    summary="Download the Excel template",
    description="One sheet per kind of data, French headers, an example row (row 2) and "
    "drop-down lists. A value typed by hand is always accepted.",
    response_class=Response,
    responses=_XLSX_RESPONSE,
    dependencies=[Depends(current_user)],
)
def template() -> Response:
    return _xlsx(writer.template(), "modele-edt-optim.xlsx")


@router.get(
    "/establishments/{establishment_id}/export.xlsx",
    summary="Export as an Excel workbook",
    description="Same layout as the template; works on incomplete data too.",
    response_class=Response,
    responses=_XLSX_RESPONSE,
)
def export_xlsx(establishment: EstablishmentDep, session: SessionDep) -> Response:
    return _xlsx(writer.export(instance_data(session, establishment)), f"{establishment.id}.xlsx")


@router.post(
    "/establishments/{establishment_id}/excel/preview",
    summary="Preview the import of an Excel workbook",
    description="Reads an .xlsx file (5 MB at most, 2000 data rows per sheet) and returns "
    "the Instance it holds, with every error and warning located on its sheet, row and "
    "column, and proposals on the group names (`naming`). **Nothing is written**: confirm "
    "with `POST .../excel/import`, the returned `instance` and the decisions. Without a "
    "`naming` field the decisions remembered for the establishment are applied; with one, "
    "exactly those. Invalid content is a normal answer (200, `valid: false`); a file that "
    "is not a workbook is refused (413, 415, 422).",
    openapi_extra=_UPLOAD_BODY,
    responses=_REJECTED,
)
async def preview(
    request: Request, establishment: EstablishmentDep, session: SessionDep
) -> ExcelPreview:
    # Size checked before the body is read: the multipart parser would spool any size.
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise ApiError(411, "length-required", "Length required", "Content-Length is required")
    if int(length) > _MAX_BODY:
        raise _rejected(too_large(f"the file exceeds {MAX_BYTES // (1024 * 1024)} MB"))
    async with request.form(max_files=1, max_fields=1) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise _rejected(RejectedFileError(422, "excel_no_file", "a 'file' field is required"))
        content = await upload.read(MAX_BYTES + 1)
        filename = upload.filename
        naming = form.get("naming")
    choices = None
    if naming is not None:
        if not isinstance(naming, str):
            raise unprocessable("'naming' must be a text field", [])
        try:
            choices = NamingChoices.model_validate_json(naming)
        except ValidationError as exc:
            raise unprocessable(
                "'naming' is not valid",
                [ErrorItem(code="invalid_naming", message=str(e["msg"])) for e in exc.errors()],
            ) from exc
    try:
        check_file(filename, content)
        memory = await run_in_threadpool(load_memory, session, establishment.id)
        return await run_in_threadpool(reader.read_workbook, content, choices, memory)
    except RejectedFileError as exc:
        raise _rejected(exc) from exc


class ExcelImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    instance: dict[str, Any] = Field(description="The `instance` of the preview")
    naming: NamingChoices = Field(
        default_factory=NamingChoices,
        description="The decisions of the preview, remembered for the next imports",
    )


@router.post(
    "/establishments/{establishment_id}/excel/import",
    summary="Import a previewed Excel workbook",
    description="Writes the `instance` of a preview exactly as `POST .../import` does "
    "(422, 409 unless `replace=true`) and, in the same transaction, remembers the "
    "group-name decisions: accepted ones are applied at the next imports, refused ones are "
    "not proposed again.",
)
def import_excel(
    establishment: EstablishmentDep,
    session: SessionDep,
    user: CurrentUserDep,
    body: ExcelImport,
    replace: Annotated[bool, Query(description="Replace the existing data")] = False,
) -> ImportSummary:
    summary = store_document(session, establishment, body.instance, replace)
    remember(session, establishment.id, user.id, body.naming)
    session.commit()
    return summary


class GroupAliasRead(BaseModel):
    """A remembered decision. Names are keys (casefolded, accents and separators removed)."""

    id: uuid.UUID
    kind: db.NamingKind
    decision: db.NamingDecision
    alias_key: str | None = Field(description="alias: the spelling")
    group_key: str | None = Field(description="alias: the group it means (or not)")
    group_keys: list[str] | None = Field(description="section: its groups")
    section_name: str | None = Field(description="section: its name (accepted)")
    created_at: datetime


@router.get(
    "/establishments/{establishment_id}/group-aliases",
    summary="List the remembered group-name decisions",
    description="Decisions of earlier Excel imports (admins): accepted ones are applied at "
    "the next imports, refused ones are not proposed again.",
)
def list_group_aliases(
    establishment: AdminEstablishmentDep, session: SessionDep
) -> list[GroupAliasRead]:
    rows = session.scalars(
        select(db.GroupAlias)
        .where(db.GroupAlias.establishment_id == establishment.id)
        .order_by(db.GroupAlias.kind, db.GroupAlias.created_at, db.GroupAlias.id)
    )
    return [
        GroupAliasRead(
            id=r.id,
            kind=r.kind,
            decision=r.decision,
            alias_key=r.alias_key,
            group_key=r.group_key,
            group_keys=r.group_keys,
            section_name=r.section_name,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.delete(
    "/establishments/{establishment_id}/group-aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Forget a group-name decision",
    description="The next imports propose it again.",
)
def delete_group_alias(
    establishment: AdminEstablishmentDep, session: SessionDep, alias_id: uuid.UUID
) -> None:
    row = session.get(db.GroupAlias, alias_id)
    if row is None or row.establishment_id != establishment.id:
        raise not_found("group alias", str(alias_id))
    session.delete(row)
    session.commit()
