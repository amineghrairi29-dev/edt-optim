"""Natural-language constraints through the API: rules inline, a model in a job, the journal.

mini.json: T1 "Enseignant Maths", T2 "Enseignant Français", T3 "Enseignant Informatique"."""

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import models as db
from app.nlp_jobs import run_nlp
from app.routers import nlp as nlp_router
from nlp.model import FakeClient, ModelClient
from nlp.models import Provider
from nlp.providers import ProviderError
from tests.api.conftest import NewClient, add_member, assert_problem, imported, make_user, sign_in
from tests.api.scenario_helpers import create, published

AMBIGUOUS = "Enseignant Français absent lundi mais pas mardi"  # "ou": not for the rules


def url(eid: str, *rest: str) -> str:
    return "/".join([f"/establishments/{eid}/nlp", *rest])


def interpret(client: TestClient, eid: str, sentence: str, **body: Any) -> Any:
    return client.post(
        url(eid, "interpretations"),
        json={"sentence": sentence, "target": "unavailability", **body},
    )


@pytest.fixture
def with_model(monkeypatch: pytest.MonkeyPatch) -> Settings:
    settings = get_settings()
    monkeypatch.setattr(settings, "nlp_ollama_url", "http://ollama.test:11434")
    return settings


@pytest.fixture
def worker_up(app: FastAPI) -> Iterator[None]:
    app.dependency_overrides[nlp_router.get_nlp_presence] = lambda: lambda: True
    yield
    del app.dependency_overrides[nlp_router.get_nlp_presence]


def test_the_rules_answer_in_the_request(client: TestClient) -> None:
    eid = imported(client)
    response = interpret(client, eid, "Enseignant Français absent lundi matin")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["provider"], body["error"], body["sent"]) == (
        "succeeded",
        "rules",
        None,
        None,
    )
    assert body["result"]["changes"] == [
        {
            "type": "teacher_unavailable",
            "label": None,
            "teacher_id": "T2",
            "slots": [{"day": "MON", "period": 0}, {"day": "MON", "period": 1}],
        }
    ]
    assert body["result"]["questions"] == []


def test_a_name_question_comes_back_at_once(client: TestClient) -> None:
    eid = imported(client)
    body = interpret(client, eid, "M. Dupont absent lundi").json()
    assert body["status"] == "succeeded"
    assert body["result"]["questions"][0]["code"] == "unknown_name"
    assert body["result"]["questions"][0]["about"] == "M. Dupont"


def test_what_the_rules_leave_without_a_model_or_a_worker(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, nlp_sent: list[uuid.UUID]
) -> None:
    eid = imported(client)
    monkeypatch.setattr(get_settings(), "nlp_ollama_url", "")
    body = interpret(client, eid, AMBIGUOUS).json()
    assert (body["status"], body["error"], body["result"]) == ("failed", "no_model", None)
    monkeypatch.setattr(get_settings(), "nlp_ollama_url", "http://ollama.test:11434")
    body = interpret(client, eid, AMBIGUOUS).json()  # no worker reads the "nlp" queue
    assert (body["status"], body["error"]) == ("failed", "no_worker")
    assert nlp_sent == []


@pytest.mark.usefixtures("with_model", "worker_up")
def test_what_the_rules_leave_goes_to_a_job(client: TestClient, nlp_sent: list[uuid.UUID]) -> None:
    eid = imported(client)
    response = interpret(client, eid, AMBIGUOUS)
    assert response.status_code == 202, response.text
    body = response.json()
    assert (body["status"], body["result"]) == ("queued", None)
    assert nlp_sent == [uuid.UUID(body["id"])]
    assert client.get(url(eid, "interpretations", body["id"])).json()["status"] == "queued"


def test_the_body_says_where_the_sentence_was_typed(client: TestClient, session: Session) -> None:
    eid, term_id, _ = published(client, session)
    scenario = create(client, eid, term_id)
    for body in (
        {"target": "scenario"},
        {"target": "scenario", "term_id": term_id},
        {"target": "unavailability", "term_id": term_id, "scenario_id": scenario["id"]},
    ):
        response = client.post(url(eid, "interpretations"), json={"sentence": "x", **body})
        assert response.status_code == 422, body
    other = str(uuid.uuid4())
    response = interpret(
        client, eid, "vendredi fermé", target="scenario", term_id=term_id, scenario_id=other
    )
    assert_problem(response, 404, "not-found")


def test_a_scenario_sentence_reads_the_scenario(client: TestClient, session: Session) -> None:
    eid, term_id, _ = published(client, session)
    scenario = create(client, eid, term_id)
    body = interpret(
        client,
        eid,
        "vendredi fermé",
        target="scenario",
        term_id=term_id,
        scenario_id=scenario["id"],
    ).json()
    assert body["result"]["changes"] == [
        {"type": "close_slot", "label": None, "slot": {"day": "FRI", "period": None}}
    ]
    # The teachers' page takes teacher changes only.
    body = interpret(client, eid, "vendredi fermé").json()
    assert [q["code"] for q in body["result"]["questions"]] == ["unsupported"]


def given(*clients: ModelClient) -> Callable[[Settings, db.Establishment], list[ModelClient]]:
    return lambda settings, establishment: list(clients)


def _queued(client: TestClient, eid: str) -> uuid.UUID:
    return uuid.UUID(interpret(client, eid, AMBIGUOUS).json()["id"])


def _answer(teacher: str = "T1") -> str:
    change = {"type": "teacher_unavailable", "teacher_id": teacher, "slots": [{"day": "MON"}]}
    return json.dumps({"changes": [change]})


class Down:
    @property
    def provider(self) -> Provider:
        return "ollama"

    @property
    def online(self) -> bool:
        return False

    def complete(self, messages: Any, schema: Any) -> str:
        raise ProviderError("ollama", "unreachable", "ConnectError")


@pytest.mark.usefixtures("with_model", "worker_up")
def test_the_worker_reads_with_the_first_model_that_answers(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    rid = _queued(client, eid)
    fake = FakeClient({"T2 absent lundi mais pas mardi": _answer("T2")})
    models: list[ModelClient] = [Down(), fake]
    status = run_nlp(rid, lambda: nullcontext(session), get_settings(), given(*models))
    assert status is db.JobStatus.SUCCEEDED
    body = client.get(url(eid, "interpretations", rid.hex)).json()
    assert (body["status"], body["provider"], body["sent"]) == (
        "succeeded",
        "fake",
        "T2 absent lundi mais pas mardi",
    )
    assert body["result"]["changes"][0]["teacher_id"] == "T2"
    assert "Français" not in json.dumps(fake.calls)
    # A redelivered task does nothing.
    assert run_nlp(rid, lambda: nullcontext(session), get_settings(), given(*models)) is None


@pytest.mark.usefixtures("with_model", "worker_up")
def test_when_no_model_answers_the_job_fails_with_the_reason(
    client: TestClient, session: Session
) -> None:
    eid = imported(client)
    rid = _queued(client, eid)
    status = run_nlp(rid, lambda: nullcontext(session), get_settings(), given(Down()))
    assert status is db.JobStatus.FAILED
    body = client.get(url(eid, "interpretations", str(rid))).json()
    assert (body["status"], body["error"], body["result"]) == ("failed", "unreachable", None)


def test_decisions_one_per_change(client: TestClient) -> None:
    eid = imported(client)
    rid = interpret(client, eid, "T1 et T2 absents lundi").json()["id"]
    path = url(eid, "interpretations", rid, "decisions")
    assert_problem(client.put(path, json={"decisions": ["accepted"]}), 422, "invalid-data")
    body = client.put(path, json={"decisions": ["accepted", "refused"]}).json()
    assert body["decisions"] == ["accepted", "refused"]
    failed = interpret(client, eid, AMBIGUOUS).json()["id"]  # no model: failed
    response = client.put(url(eid, "interpretations", failed, "decisions"), json={"decisions": []})
    assert_problem(response, 409, "conflict")


def test_the_journal_is_for_admins_and_purged(
    client: TestClient, session: Session, new_client: NewClient
) -> None:
    eid = imported(client)
    first = interpret(client, eid, "T1 absent lundi").json()["id"]
    old = session.get_one(db.NlpInterpretation, uuid.UUID(first))
    old.created_at = datetime.now(UTC) - timedelta(days=get_settings().nlp_journal_days + 1)
    session.commit()
    second = interpret(client, eid, "T2 absent mardi").json()["id"]  # purges the old one
    assert [r["id"] for r in client.get(url(eid, "interpretations")).json()] == [second]
    reader = make_user(session, "reader@a.tn")
    add_member(session, reader, eid, "reader")
    as_reader = sign_in(new_client(), session, reader)
    for response in (
        as_reader.get(url(eid, "interpretations")),
        as_reader.get(url(eid, "interpretations", second)),
        interpret(as_reader, eid, "T1 absent lundi"),
    ):
        assert assert_problem(response, 403, "forbidden")["errors"][0]["code"] == "forbidden_role"


def test_another_establishments_interpretation_is_unknown(client: TestClient) -> None:
    eid, other = imported(client), imported(client)
    rid = interpret(client, eid, "T1 absent lundi").json()["id"]
    assert_problem(client.get(url(other, "interpretations", rid)), 404, "not-found")


def test_the_online_model_is_off_until_allowed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    eid = imported(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "nlp_ollama_url", "")
    assert client.get(url(eid, "settings")).json() == {
        "online_allowed": False,
        "local_model": None,
        "online_model": None,
    }
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "groq_api_key", SecretStr("k-test"))
    assert interpret(client, eid, AMBIGUOUS).json()["error"] == "no_model"  # not allowed yet
    body = client.put(url(eid, "settings"), json={"online_allowed": True}).json()
    assert body == {
        "online_allowed": True,
        "local_model": None,
        "online_model": "openai/gpt-oss-20b",
    }
    assert interpret(client, eid, AMBIGUOUS).json()["error"] == "no_worker"  # a model now
