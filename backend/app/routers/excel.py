"""Excel exchange: template, export, and a preview of an import (nothing is written).

The import itself is confirmed with ``POST .../import``, with the Instance of the preview:
one write path for JSON and Excel.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from starlette.datastructures import UploadFile

from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, Problem
from app.excel import reader, writer
from app.excel.reader import ExcelPreview
from app.excel.upload import MAX_BYTES, RejectedFileError, check_file, too_large
from app.mapping import instance_data
from app.routers.deps import EstablishmentDep, SessionDep, current_user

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
                    "properties": {"file": {"type": "string", "format": "binary"}},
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
    "column. **Nothing is written**: confirm with `POST .../import` and the returned "
    "`instance`. Invalid content is a normal answer (200, `valid: false`); a file that is "
    "not a workbook is refused (413, 415, 422).",
    openapi_extra=_UPLOAD_BODY,
    responses=_REJECTED,
)
async def preview(request: Request, establishment: EstablishmentDep) -> ExcelPreview:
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
    try:
        check_file(filename, content)
        return await run_in_threadpool(reader.read_workbook, content)
    except RejectedFileError as exc:
        raise _rejected(exc) from exc
