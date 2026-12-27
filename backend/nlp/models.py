"""What a sentence was understood to mean: changes to confirm, or questions for the admin."""

from enum import StrEnum
from typing import Literal

from pydantic import Field

from solver.models import FrozenModel, Id
from solver.scenario import Change

# Where the sentence is typed: a scenario takes any change below; the teachers' page only
# what a teacher can or would rather not do.
Target = Literal["scenario", "unavailability"]
ALLOWED: dict[Target, frozenset[str]] = {
    "scenario": frozenset(
        {
            "teacher_unavailable",
            "teacher_avoid",
            "close_slot",
            "open_slot",
            "set_weight",
            "remove_room",
        }
    ),
    "unavailability": frozenset({"teacher_unavailable", "teacher_avoid"}),
}
# Adding a room or a group needs figures (capacity, ids): the scenario form does it.

EntityKind = Literal["teacher", "room"]


class QuestionCode(StrEnum):
    UNKNOWN_NAME = "unknown_name"  # a name that matches nobody
    AMBIGUOUS_NAME = "ambiguous_name"  # a name that matches several
    DAY_NOT_IN_GRID = "day_not_in_grid"  # a day the grid does not have
    ONE_OFF_DATE = "one_off_date"  # a precise date: only the typical week is handled
    UNSUPPORTED = "unsupported"  # understood, but no change of this page says it
    NOT_UNDERSTOOD = "not_understood"
    INVALID_OUTPUT = "invalid_output"  # a model's answer failed validation twice


class Candidate(FrozenModel):
    id: Id
    kind: EntityKind


class Question(FrozenModel):
    code: QuestionCode
    # The words of the sentence the question is about, as typed (never sent anywhere).
    about: str | None = Field(default=None, max_length=500)
    candidates: tuple[Candidate, ...] = ()


Provider = Literal["rules", "ollama", "groq", "fake"]


class Interpretation(FrozenModel):
    """Changes to confirm one by one, and questions; both may be empty only when the
    sentence asks for nothing (then a NOT_UNDERSTOOD question is given instead)."""

    changes: tuple[Change, ...] = ()
    questions: tuple[Question, ...] = ()
    provider: Provider


def not_understood(provider: Provider, about: str | None = None) -> Interpretation:
    return Interpretation(
        provider=provider, questions=(Question(code=QuestionCode.NOT_UNDERSTOOD, about=about),)
    )
