"""The model path (nlp.model): names never sent, answers checked, one repair."""

import json
from typing import Any

import pytest

from nlp.model import FakeClient, context, interpret, with_model
from nlp.models import QuestionCode
from solver.models import Day, Instance
from solver.scenario import CloseSlot, DaySlot, TeacherUnavailable

NAMES = {"T1": "Selma Bou Zarnad", "T2": "Karim Haddouri", "T3": "Karim Ferjouli"}


@pytest.fixture
def instance(mini_data: dict[str, Any]) -> Instance:
    for teacher in mini_data["teachers"]:
        teacher["name"] = NAMES[teacher["id"]]
    return Instance.model_validate(mini_data)


def unavailable(teacher: str, day: str) -> str:
    change = {"type": "teacher_unavailable", "teacher_id": teacher, "slots": [{"day": day}]}
    return json.dumps({"changes": [change]})


SENTENCE = "Selma Bou Zarnad absente lundi mais pas mardi, plutôt lundi"  # not for the rules


def sent(client: FakeClient) -> str:
    return json.dumps(client.calls)


def test_the_model_sees_ids_never_names(instance: Instance) -> None:
    text = "T1 absente lundi mais pas mardi, plutôt lundi"
    client = FakeClient({text: unavailable("T1", "MON")})
    result = interpret(SENTENCE, instance, "scenario", client)
    assert result.provider == "fake"
    assert result.changes == (TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),)),)
    for name in NAMES.values():
        for part in name.split():
            assert part not in sent(client)
    assert "T1, T2, T3" in client.calls[0][0]["content"]  # ids as context


def test_one_repair_attempt_with_the_errors(instance: Instance) -> None:
    text = "T1 absente lundi mais pas mardi, plutôt lundi"
    client = FakeClient({text: [unavailable("T9", "MON"), unavailable("T1", "MON")]})
    result = with_model(SENTENCE, instance, "scenario", client)
    assert len(result.changes) == 1
    assert len(client.calls) == 2
    repair = client.calls[1][-1]["content"]
    assert "changes[0]: unknown teacher id T9" in repair


def test_two_bad_answers_become_a_question(instance: Instance) -> None:
    text = "T1 absente lundi mais pas mardi, plutôt lundi"
    client = FakeClient({text: ["not json", unavailable("T1", "SUN")]})
    result = with_model(SENTENCE, instance, "scenario", client)
    assert result.changes == ()
    assert [q.code for q in result.questions] == [QuestionCode.INVALID_OUTPUT]
    assert len(client.calls) == 2


def test_a_teacher_the_sentence_does_not_name_is_refused(instance: Instance) -> None:
    # A model guesses an id rather than ask: the answer is sent back once, then is a question.
    text = "bonjour"
    client = FakeClient({text: [unavailable("T1", "MON"), unavailable("T2", "MON")]})
    result = with_model(text, instance, "scenario", client)
    assert result.changes == ()
    assert [q.code for q in result.questions] == [QuestionCode.INVALID_OUTPUT]
    assert "T1 is not in the sentence" in client.calls[1][-1]["content"]


CLOSE_MONDAY = '{"changes": [{"type": "close_slot", "slot": {"day": "MON"}}], "questions": []}'


def test_a_slot_closed_when_the_sentence_closes_nothing_is_refused(instance: Instance) -> None:
    # A greeting read as "open Monday", a weight as "close the last period": guesses.
    client = FakeClient({"3aslema lundi": [CLOSE_MONDAY, CLOSE_MONDAY]})
    result = with_model("3aslema lundi", instance, "scenario", client)
    assert result.changes == ()
    assert "close_slot: the sentence says nothing of the kind" in client.calls[1][-1]["content"]
    client = FakeClient({"lundi fermé, sauf erreur": CLOSE_MONDAY})
    assert with_model("lundi fermé, sauf erreur", instance, "scenario", client).changes == (
        CloseSlot(slot=DaySlot(day=Day.MON)),
    )


def test_a_named_teacher_passes_the_check(instance: Instance) -> None:
    text = "T1 absente lundi, mais pas le matin"
    client = FakeClient({text: unavailable("T1", "MON")})
    result = with_model(
        "Selma Bou Zarnad absente lundi, mais pas le matin", instance, "scenario", client
    )
    assert result.changes == (TeacherUnavailable(teacher_id="T1", slots=(DaySlot(day=Day.MON),)),)


def test_names_are_asked_about_before_any_model(instance: Instance) -> None:
    client = FakeClient()
    result = with_model("Karim absent lundi mais pas mardi", instance, "scenario", client)
    assert [q.code for q in result.questions] == [QuestionCode.AMBIGUOUS_NAME]
    assert client.calls == []


def test_the_rules_answer_first_and_nothing_without_a_model(instance: Instance) -> None:
    client = FakeClient()
    assert interpret("T2 absent lundi", instance, "scenario", client).provider == "rules"
    assert client.calls == []
    alone = interpret(SENTENCE, instance, "scenario")
    assert [q.code for q in alone.questions] == [QuestionCode.NOT_UNDERSTOOD]


def test_the_context_has_ids_grid_and_the_page_types(instance: Instance) -> None:
    text = context(instance, "unavailability")
    assert "Teacher ids: T1, T2, T3" in text
    assert "0: 08:30-10:00" in text
    assert "Morning periods: [0, 1]; afternoon periods: [2, 3]" in text
    assert "Allowed change types: teacher_avoid, teacher_unavailable" in text
    assert "Weight criteria" not in text
    assert "Weight criteria: group_gap" in context(instance, "scenario")
