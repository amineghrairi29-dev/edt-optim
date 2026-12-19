"""One error format for the whole API: RFC 9457 problem details (application/problem+json).

    {"type": "/problems/not-found", "title": "Not found", "status": 404,
     "detail": "teacher 'T9' does not exist", "errors": []}

``errors`` lists structured items ``{code, message, entity, id, loc}`` so the interface can
point at the faulty row or field.
"""

from collections.abc import Iterable, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from solver.models import consistency_issues

PROBLEM_MEDIA_TYPE = "application/problem+json"

_ENTITY_OF_FIELD = {
    "teachers": "teacher",
    "rooms": "room",
    "groups": "group",
    "subjects": "subject",
    "lessons": "lesson",
    "grid": "grid",
    "weights": "weights",
}


class ErrorItem(BaseModel):
    code: str = Field(examples=["slot_outside_grid"])
    message: str = Field(
        examples=["teacher 'T1': unavailable slot SAT period 0 is outside the grid"]
    )
    entity: str | None = Field(default=None, examples=["teacher"])
    id: str | None = Field(default=None, examples=["T1"])
    loc: list[str | int] | None = Field(default=None, examples=[["teachers", 0, "unavailable"]])


class Problem(BaseModel):
    type: str = Field(examples=["/problems/not-found"])
    title: str = Field(examples=["Not found"])
    status: int = Field(examples=[404])
    detail: str = Field(examples=["teacher 'T9' does not exist"])
    errors: list[ErrorItem] = Field(default_factory=list)


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        slug: str,
        title: str,
        detail: str,
        errors: Iterable[ErrorItem] = (),
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.problem = Problem(
            type=f"/problems/{slug}", title=title, status=status, detail=detail, errors=list(errors)
        )
        self.headers = headers


def not_found(entity: str, entity_id: str) -> ApiError:
    return ApiError(404, "not-found", "Not found", f"{entity} '{entity_id}' does not exist")


def coded(status: int, slug: str, title: str, code: str, message: str) -> ApiError:
    """An error with one item carrying ``code`` (what the interface translates)."""
    return ApiError(status, slug, title, message, [ErrorItem(code=code, message=message)])


def not_authenticated() -> ApiError:
    return coded(
        401, "not-authenticated", "Not authenticated", "not_authenticated", "sign in first"
    )


def forbidden(code: str, message: str) -> ApiError:
    return coded(403, "forbidden", "Forbidden", code, message)


def conflict(detail: str, errors: Iterable[ErrorItem] = ()) -> ApiError:
    return ApiError(409, "conflict", "Conflict", detail, errors)


def unprocessable(detail: str, errors: Iterable[ErrorItem] = ()) -> ApiError:
    return ApiError(422, "invalid-data", "Invalid data", detail, errors)


def validation_items(error: ValidationError, data: Any = None) -> list[ErrorItem]:
    """Items of a pydantic error on an Instance (or part of one).

    Consistency issues keep their code, entity and id. Field errors get the entity and,
    when ``data`` holds the input, the id of the list item they belong to.
    """
    items = [
        ErrorItem(code=i.code.value, message=i.message, entity=i.entity, id=i.id)
        for i in consistency_issues(error)
    ]
    for detail in error.errors():
        if detail.get("ctx", {}).get("issues"):
            continue
        items.append(_field_item(detail["type"], detail["msg"], detail["loc"], data))
    return items


def _field_item(code: str, message: str, loc: Sequence[str | int], data: Any) -> ErrorItem:
    loc = [part for part in loc if part != "body"]
    entity = _ENTITY_OF_FIELD.get(str(loc[0])) if loc else None
    entity_id = None
    if entity and len(loc) > 1 and isinstance(loc[1], int) and isinstance(data, dict):
        rows = data.get(str(loc[0]))
        if isinstance(rows, list) and loc[1] < len(rows) and isinstance(rows[loc[1]], dict):
            raw_id = rows[loc[1]].get("id")
            entity_id = raw_id if isinstance(raw_id, str) else None
    where = ".".join(str(part) for part in loc)
    return ErrorItem(
        code=code,
        message=f"{where}: {message}" if where else message,
        entity=entity,
        id=entity_id,
        loc=list(loc),
    )


def _response(problem: Problem, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        problem.model_dump(mode="json"),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _response(exc.problem, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        body = exc.body if isinstance(exc.body, dict) else None
        items = [_field_item(e["type"], e["msg"], e["loc"], body) for e in exc.errors()]
        return _response(
            unprocessable("the request does not match the expected schema", items).problem
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        title = {404: "Not found", 405: "Method not allowed"}.get(exc.status_code, "Error")
        slug = title.lower().replace(" ", "-")
        return _response(
            Problem(
                type=f"/problems/{slug}",
                title=title,
                status=exc.status_code,
                detail=str(exc.detail),
            )
        )

    @app.exception_handler(IntegrityError)
    async def _integrity(_: Request, exc: IntegrityError) -> JSONResponse:
        # Safety net: routes check references and duplicates first, with clear messages.
        return _response(conflict("the change conflicts with existing data").problem)


PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem, "description": "Not signed in, or the session expired"},
    403: {"model": Problem, "description": "Role too low, or CSRF check failed"},
    404: {"model": Problem, "description": "Unknown establishment or entity"},
    409: {"model": Problem, "description": "Duplicate id, or entity still in use"},
    422: {"model": Problem, "description": "Invalid data"},
}
