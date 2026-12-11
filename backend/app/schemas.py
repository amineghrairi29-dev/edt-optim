"""API schemas.

Create and Read schemas of the business entities are the solver models themselves
(``solver.models.Teacher`` ...): one source of truth, rules not duplicated. Update
schemas are partial versions built from the same field types; the merged entity is
validated again by the solver model. Cross-entity rules stay on ``Instance``.
"""

import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.errors import ErrorItem
from solver.models import Id, Name, RoomKind, TimeSlot


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Update(_Strict):
    """PATCH body: absent fields are kept; ``null`` is refused (no field is optional)."""

    @model_validator(mode="after")
    def _no_null(self) -> Self:
        nulls = sorted(f for f in self.model_fields_set if getattr(self, f) is None)
        if nulls:
            raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return self

    def changes(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude_unset=True)


class EstablishmentCreate(_Strict):
    name: Name = Field(examples=["Centre de formation Les Berges"])


class EstablishmentUpdate(_Update):
    name: Name | None = None


class EstablishmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime


class TeacherUpdate(_Update):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"avoid": [{"day": "WED", "period": 3}]}]}
    )

    name: Name | None = None
    unavailable: frozenset[TimeSlot] | None = None
    avoid: frozenset[TimeSlot] | None = None


class RoomUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"capacity": 28}]})

    name: Name | None = None
    capacity: PositiveInt | None = None
    kind: RoomKind | None = None
    unavailable: frozenset[TimeSlot] | None = None


class GroupUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"size": 24}]})

    name: Name | None = None
    size: PositiveInt | None = None
    unavailable: frozenset[TimeSlot] | None = None


class SubjectUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"room_kind": "lab_info"}]})

    name: Name | None = None
    room_kind: RoomKind | None = None


class LessonUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"sessions_per_week": 3}]})

    group_id: Id | None = None
    subject_id: Id | None = None
    teacher_id: Id | None = None
    sessions_per_week: PositiveInt | None = None
    duration: PositiveInt | None = None


class ValidationReport(BaseModel):
    """Result of a validation: invalid data is a normal answer, not an HTTP error."""

    valid: bool
    errors: list[ErrorItem] = Field(default_factory=list)


class ImportSummary(BaseModel):
    replaced: bool  # true if existing data was replaced
    teachers: int
    rooms: int
    groups: int
    subjects: int
    lessons: int
