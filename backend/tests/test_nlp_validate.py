"""A model's answer is checked before anyone sees it (nlp.validate)."""

import json
from collections.abc import Mapping

from nlp.models import QuestionCode
from nlp.validate import ModelOutput, check, output_schema
from solver.models import Day, Instance
from solver.scenario import DaySlot, TeacherUnavailable


def answer(*changes: Mapping[str, object], questions: list[dict[str, object]] | None = None) -> str:
    return json.dumps({"changes": list(changes), "questions": questions or []})


def unavailable(teacher: str = "T1", day: str = "MON", period: int | None = 0) -> dict[str, object]:
    return {
        "type": "teacher_unavailable",
        "teacher_id": teacher,
        "slots": [{"day": day, "period": period}],
    }


def test_a_valid_answer_becomes_an_interpretation_without_labels(mini_instance: Instance) -> None:
    raw = answer({**unavailable(), "label": "invented by the model"})
    result = check(raw, mini_instance, "scenario", "ollama")
    assert not isinstance(result, list)
    assert result.provider == "ollama"
    assert result.changes == (
        TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON, period=0),)),
    )
    assert result.changes[0].label is None


def test_not_json_or_not_the_schema(mini_instance: Instance) -> None:
    for raw in ("not json", '{"changes": [{"type": "teleport"}]}', '{"changes": 3}'):
        errors = check(raw, mini_instance, "scenario", "groq")
        assert isinstance(errors, list) and errors[0].startswith("not valid JSON of the schema")


def test_every_error_is_named_for_the_repair_attempt(mini_instance: Instance) -> None:
    raw = answer(
        unavailable(teacher="T9"),
        unavailable(day="SAT"),
        unavailable(period=7),
        {"type": "remove_room", "room_id": "R9"},
    )
    assert check(raw, mini_instance, "scenario", "ollama") == [
        "changes[0]: unknown teacher id T9",
        "changes[1]: day SAT is not in the grid",
        "changes[2]: no period 7 (periods 0 to 3)",
        "changes[3]: unknown room id R9",
    ]


def test_a_type_the_page_does_not_take(mini_instance: Instance) -> None:
    raw = answer({"type": "remove_room", "room_id": "R1"})
    errors = check(raw, mini_instance, "unavailability", "ollama")
    assert errors == [
        "changes[0]: type remove_room is not allowed here "
        "(allowed: teacher_avoid, teacher_unavailable)"
    ]


def test_a_change_that_does_not_apply_is_an_error(mini_instance: Instance) -> None:
    # The same room removed twice: the dry run on the instance refuses the second one.
    remove = {"type": "remove_room", "room_id": "R1"}
    errors = check(answer(remove, remove), mini_instance, "scenario", "ollama")
    assert errors == ["changes[1]: unknown room 'R1'"]


def test_questions_and_nothing(mini_instance: Instance) -> None:
    raw = answer(questions=[{"code": "unknown_name", "about": "X"}])
    result = check(raw, mini_instance, "scenario", "ollama")
    assert not isinstance(result, list)
    assert [(q.code, q.about) for q in result.questions] == [(QuestionCode.UNKNOWN_NAME, "X")]
    empty = check(answer(), mini_instance, "scenario", "ollama")
    assert not isinstance(empty, list)
    assert [q.code for q in empty.questions] == [QuestionCode.NOT_UNDERSTOOD]


def test_the_schema_is_the_one_checked() -> None:
    schema = output_schema()
    assert schema == ModelOutput.model_json_schema()
    assert set(schema["properties"]) == {"changes", "questions"}
