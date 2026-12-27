"""A model's answer, checked before anyone sees it.

The answer must be JSON of ``ModelOutput``'s schema (given to the model as its structured
output). Then every change must be of a type the page takes, name a teacher or a room the
model was given (by id), a day of the grid (except to open one) and an existing period, and
apply to the instance without issue. Errors come back as short English lines, for the one
repair attempt; a label the model invents is dropped (labels are the admin's).
"""

import json
from typing import Any, Literal

from pydantic import Field, ValidationError

from nlp.models import ALLOWED, Interpretation, Provider, Question, QuestionCode, Target
from solver.models import FrozenModel, Instance
from solver.scenario import (
    Change,
    CloseSlot,
    DaySlot,
    OpenSlot,
    RemoveRoom,
    TeacherAvoid,
    TeacherUnavailable,
    apply_changes,
)

MAX_ITEMS = 20


class ModelQuestion(FrozenModel):
    code: Literal[
        "unknown_name",
        "ambiguous_name",
        "day_not_in_grid",
        "one_off_date",
        "not_understood",
        "unsupported",
    ]
    about: str | None = Field(default=None, max_length=200)


class ModelOutput(FrozenModel):
    changes: list[Change] = Field(default_factory=list, max_length=MAX_ITEMS)
    questions: list[ModelQuestion] = Field(default_factory=list, max_length=MAX_ITEMS)


def output_schema() -> dict[str, Any]:
    """The JSON schema a model's answer follows."""
    return ModelOutput.model_json_schema()


def _slots(change: Change) -> list[DaySlot]:
    match change:
        case TeacherUnavailable(slots=s) | TeacherAvoid(slots=s):
            return list(s)
        case CloseSlot(slot=s) | OpenSlot(slot=s):
            return [s]
    return []


def check(
    raw: str, instance: Instance, target: Target, provider: Provider
) -> Interpretation | list[str]:
    """The answer as an Interpretation, or the errors found in it."""
    try:
        output = ModelOutput.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        text = str(exc).splitlines()
        return [f"not valid JSON of the schema: {' '.join(text[:6])}"]
    teachers = {t.id for t in instance.teachers}
    rooms = {r.id for r in instance.rooms}
    count = len(instance.grid.periods)
    errors: list[str] = []
    changes: list[Change] = []
    for i, change in enumerate(output.changes):
        where = f"changes[{i}]"
        if change.type not in ALLOWED[target]:
            allowed = ", ".join(sorted(ALLOWED[target]))
            errors.append(f"{where}: type {change.type} is not allowed here (allowed: {allowed})")
            continue
        if (
            isinstance(change, TeacherUnavailable | TeacherAvoid)
            and change.teacher_id not in teachers
        ):
            errors.append(f"{where}: unknown teacher id {change.teacher_id}")
        if isinstance(change, RemoveRoom) and change.room_id not in rooms:
            errors.append(f"{where}: unknown room id {change.room_id}")
        for s in _slots(change):
            if s.day not in instance.grid.days and not isinstance(change, OpenSlot):
                errors.append(f"{where}: day {s.day.value} is not in the grid")
            if s.period is not None and s.period >= count:
                errors.append(f"{where}: no period {s.period} (periods 0 to {count - 1})")
        changes.append(change.model_copy(update={"label": None}))
    if not errors:
        base = json.loads(instance.model_dump_json())
        _, issues = apply_changes(base, changes)
        errors += [f"changes[{issue.index}]: {issue.message}" for issue in issues]
    if errors:
        return errors
    questions = tuple(Question(code=QuestionCode(q.code), about=q.about) for q in output.questions)
    if not changes and not questions:
        questions = (Question(code=QuestionCode.NOT_UNDERSTOOD),)
    return Interpretation(provider=provider, changes=tuple(changes), questions=questions)
