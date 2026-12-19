"""API schemas.

Create and Read schemas of the business entities are the solver models themselves
(``solver.models.Teacher`` ...): one source of truth, rules not duplicated. Update
schemas are partial versions built from the same field types; the merged entity is
validated again by the solver model. Cross-entity rules stay on ``Instance``.
"""

import uuid
from datetime import datetime
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

from app.db.models import JobStatus
from app.errors import ErrorItem
from app.export.tiles import TileName
from solver.models import Id, Name, RoomKind, TimeSlot
from solver.result import ModelStats, ScoreReport, SolveMode, SolveReason, SolveStatus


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


class SubjectColourUpdate(_Strict):
    colour: TileName = Field(examples=["saffron"])


class SubjectColour(BaseModel):
    subject_id: str
    colour: TileName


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


# --- solves ----------------------------------------------------------------------------


class SolveRequest(_Strict):
    time_limit_s: int = Field(default=60, ge=1, le=600, description="Search time limit")
    seed: NonNegativeInt = Field(default=0, description="Random seed of the search")
    mode: SolveMode = Field(default=SolveMode.AUTO, description="auto, two_phase or direct")


class SolveParams(BaseModel):
    time_limit_s: int
    seed: int
    num_workers: int  # CP-SAT threads used by the worker


class SolveRunSummary(BaseModel):
    """A solve run. ``job_status`` is the job's life cycle; ``status`` the solver's answer
    (a succeeded job can say INFEASIBLE)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_status: JobStatus
    requested_mode: SolveMode
    params: SolveParams
    mode: SolveMode | None = None
    fallback_used: bool | None = None
    status: SolveStatus | None = None
    reason: SolveReason | None = None
    objective_value: int | None = None
    best_bound: int | None = None
    gap_pct: float | None = None
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class SolveRunRead(SolveRunSummary):
    stats: ModelStats | None = None
    score: ScoreReport | None = None
