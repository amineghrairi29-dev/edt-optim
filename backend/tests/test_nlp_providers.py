"""Ollama and Groq behind a mocked transport (nlp.providers); what leaves is checked
(aliases, masks). No request reaches the network in tests (conftest)."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from nlp.model import Aliases, FakeClient, mask, with_model
from nlp.models import QuestionCode
from nlp.providers import GroqClient, OllamaClient, ProviderError
from nlp.validate import output_schema
from solver.models import Day, Instance
from solver.scenario import DaySlot, TeacherUnavailable

ANSWER = json.dumps(
    {"changes": [{"type": "teacher_unavailable", "teacher_id": "T1", "slots": [{"day": "MON"}]}]}
)
MESSAGES: list[Any] = [{"role": "user", "content": "T1 absent lundi"}]


def transport(
    handler: Callable[[httpx.Request], httpx.Response], seen: list[httpx.Request]
) -> httpx.MockTransport:
    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return httpx.MockTransport(record)


def test_ollama_gets_the_schema_without_reasoning_and_with_limits() -> None:
    seen: list[httpx.Request] = []
    reply = httpx.Response(200, json={"message": {"role": "assistant", "content": ANSWER}})
    client = OllamaClient(
        url="http://ollama:11434/", model="qwen3:8b", transport=transport(lambda r: reply, seen)
    )
    assert client.complete(MESSAGES, output_schema()) == ANSWER
    assert str(seen[0].url) == "http://ollama:11434/api/chat"
    body = json.loads(seen[0].content)
    assert body["model"] == "qwen3:8b"
    assert body["stream"] is False
    assert body["format"] == output_schema()
    assert body["think"] is False
    assert body["options"] == {"temperature": 0, "num_predict": 1024}
    assert not client.online


def test_ollama_waits_a_bounded_time() -> None:
    seen: list[httpx.Request] = []
    reply = httpx.Response(200, json={"message": {"content": ANSWER}})
    OllamaClient(timeout=45, transport=transport(lambda r: reply, seen)).complete(MESSAGES, {})
    assert seen[0].extensions["timeout"] == {"connect": 45, "read": 45, "write": 45, "pool": 45}


def test_an_answer_cut_by_the_token_limit_is_refused() -> None:
    # What a thinking model does when its reasoning eats the budget: no answer, "length".
    reply = httpx.Response(
        200, json={"message": {"content": ""}, "done_reason": "length", "eval_count": 1024}
    )
    client = OllamaClient(transport=transport(lambda r: reply, []))
    with pytest.raises(ProviderError) as error:
        client.complete(MESSAGES, {})
    assert (error.value.provider, error.value.code) == ("ollama", "bad_response")


def test_groq_gets_the_key_and_a_json_schema() -> None:
    seen: list[httpx.Request] = []
    reply = httpx.Response(200, json={"choices": [{"message": {"content": ANSWER}}]})
    client = GroqClient(api_key="k-test", transport=transport(lambda r: reply, seen))
    assert client.complete(MESSAGES, output_schema()) == ANSWER
    assert str(seen[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer k-test"
    body = json.loads(seen[0].content)
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["temperature"] == 0
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == output_schema()
    assert client.online


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(429), "rate_limited"),
        (httpx.Response(401), "refused"),
        (httpx.Response(500), "bad_response"),
        (httpx.Response(200, text="<html>"), "bad_response"),
        (httpx.Response(200, json={"choices": []}), "bad_response"),
    ],
)
def test_failures_are_provider_errors(response: httpx.Response, code: str) -> None:
    client = GroqClient(api_key="k", transport=transport(lambda r: response, []))
    with pytest.raises(ProviderError) as error:
        client.complete(MESSAGES, {})
    assert (error.value.provider, error.value.code) == ("groq", code)


def test_an_unreachable_ollama_is_a_provider_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = OllamaClient(transport=transport(refuse, []))
    with pytest.raises(ProviderError) as error:
        client.complete(MESSAGES, {})
    assert error.value.code == "unreachable"


def test_the_network_is_closed_in_tests() -> None:
    with pytest.raises(RuntimeError, match="no network in tests"):
        OllamaClient(url="http://localhost:11434").complete(MESSAGES, {})


@pytest.fixture
def named_ids(mini_data: dict[str, Any]) -> Instance:
    """Ids typed as names by an admin: they must not leave either."""
    rename = {"T1": "BOUZARNAD", "T2": "HADDOURI", "T3": "FERJOULI"}
    mini_data["teachers"] = [
        {**t, "id": rename[t["id"]], "name": n}
        for t, n in zip(
            mini_data["teachers"],
            ("Selma Bou Zarnad", "Karim Haddouri", "Karim Ferjouli"),
            strict=True,
        )
    ]
    for lesson in mini_data["lessons"]:
        lesson["teacher_id"] = rename[lesson["teacher_id"]]
    return Instance.model_validate(mini_data)


def test_aliases_go_out_and_real_ids_come_back(named_ids: Instance) -> None:
    sentence = "Selma Bou Zarnad absente lundi mais pas mardi, plutôt lundi"
    client = FakeClient({"T1 absente lundi mais pas mardi, plutôt lundi": ANSWER})
    result = with_model(sentence, named_ids, "scenario", client)
    assert result.changes == (
        TeacherUnavailable(teacher_id="BOUZARNAD", slots=(DaySlot(day=Day.MON),)),
    )
    sent = json.dumps(client.calls)
    for secret in ("BOUZARNAD", "HADDOURI", "FERJOULI", "Zarnad", "Selma"):
        assert secret not in sent


def test_repair_errors_name_aliases_not_ids(named_ids: Instance) -> None:
    remove = {"type": "remove_room", "room_id": "R1"}
    twice = json.dumps({"changes": [remove, remove]})
    client = FakeClient({"Karim Ferjouli X": [twice, twice]})
    with_model("Karim Ferjouli X", named_ids, "scenario", client)
    # FakeClient keys by the text sent: the name became its alias, so no canned answer.
    assert "Ferjouli" not in json.dumps(client.calls)
    aliases = Aliases.of(named_ids)
    assert (
        aliases.hide("changes[0]: unknown teacher 'HADDOURI'") == "changes[0]: unknown teacher 'T2'"
    )


def test_online_models_see_masks_for_unknown_words(named_ids: Instance) -> None:
    aliases = Aliases.of(named_ids)
    text = "Mme T1 et Dupont absents lundi après 14h30, Dupont aussi le 2e créneau"
    assert mask(text, aliases) == ("Mme T1 et X1 absents lundi après 14h30, X1 X2 le 2e créneau")
    client = FakeClient(is_online=True)
    with_model(
        "Selma Bou Zarnad et Trabelsi absentes lundi mais pas mardi", named_ids, "scenario", client
    )
    user = client.calls[0][1]["content"]
    assert user == "T1 et X1 absentes lundi mais pas mardi"
    result = with_model("Karim Haddouri absent lundi mais pas mardi", named_ids, "scenario", client)
    assert [q.code for q in result.questions] == [QuestionCode.NOT_UNDERSTOOD]
