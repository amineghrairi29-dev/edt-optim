"""Natural-language constraints in the API (phase D, item 2; docs/decisions.md).

The rules read a sentence inline, in the request. What they leave goes to a language model in
a job (queue "nlp"): the API never waits for a model. The journal row carries the job: the
worker reads the sentence from it (nothing of the sentence goes through Redis) and writes the
result back. Nothing is applied here: the admin confirms each change on the page, which then
saves it through the usual routes, and the decisions are recorded in the journal.
"""

import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import models as db
from app.mapping import instance_data
from nlp.model import ModelClient, with_model
from nlp.models import Interpretation, Target
from nlp.providers import GroqClient, OllamaClient, ProviderError
from solver.models import Instance
from solver.scenario import CHANGES, apply_changes


class InstanceUnavailableError(Exception):
    """The data the sentence is about cannot be read (no grid yet, a scenario gone...)."""


def instance_for(session: Session, row: db.NlpInterpretation) -> Instance:
    """The instance a sentence is read against: the scenario with its changes so far, or the
    establishment's data (teachers' page)."""
    if row.target is db.NlpTarget.SCENARIO:
        scenario = session.get(db.Scenario, row.scenario_id) if row.scenario_id else None
        if scenario is None:
            raise InstanceUnavailableError("scenario")
        data, _ = apply_changes(scenario.base_snapshot, CHANGES.validate_python(scenario.changes))
    else:
        establishment = session.get(db.Establishment, row.establishment_id)
        if establishment is None:
            raise InstanceUnavailableError("establishment")
        data = instance_data(session, establishment)
    try:
        return Instance.model_validate(data)
    except ValueError as exc:
        raise InstanceUnavailableError("invalid") from exc


def clients(settings: Settings, establishment: db.Establishment) -> list[ModelClient]:
    """The models to try, in order: the local one, then the online one where allowed."""
    found: list[ModelClient] = []
    if settings.nlp_ollama_url:
        found.append(OllamaClient(url=settings.nlp_ollama_url, model=settings.nlp_ollama_model))
    key = settings.groq_api_key.get_secret_value()
    if key and establishment.nlp_online_allowed:
        found.append(GroqClient(api_key=key, model=settings.nlp_groq_model))
    return found


def model_name(client: ModelClient) -> str | None:
    return getattr(client, "model", None)


def result_of(interpretation: Interpretation) -> dict[str, Any]:
    return interpretation.model_dump(mode="json", include={"changes", "questions"})


def purge(session: Session, establishment_id: uuid.UUID, days: int) -> None:
    """Journal rows older than ``days``, for one establishment (run at each new sentence)."""
    session.execute(
        delete(db.NlpInterpretation).where(
            db.NlpInterpretation.establishment_id == establishment_id,
            db.NlpInterpretation.created_at < func.now() - timedelta(days=days),
        )
    )


def run_nlp(
    interpretation_id: uuid.UUID,
    session_factory: Callable[[], AbstractContextManager[Session]],
    settings: Settings,
    make_clients: Callable[[Settings, db.Establishment], list[ModelClient]] = clients,
) -> db.JobStatus | None:
    """The worker's side: read the sentence with the first model that answers."""
    with session_factory() as session:
        row = session.get(db.NlpInterpretation, interpretation_id)
        if row is None or row.status is not db.JobStatus.QUEUED:
            return None  # purged, or already taken (a redelivery)
        row.status = db.JobStatus.RUNNING
        session.commit()
        establishment = session.get(db.Establishment, row.establishment_id)
        try:
            instance = instance_for(session, row)
        except InstanceUnavailableError:
            return _finish(session, row, error="no_data")
        available = make_clients(settings, establishment) if establishment else []
        if not available:
            return _finish(session, row, error="no_model")
        error = "no_model"
        target: Target = row.target.value
        for client in available:

            def sent(text: str, row: db.NlpInterpretation = row) -> None:
                row.sent = text

            try:
                result = with_model(row.sentence, instance, target, client, on_sent=sent)
            except ProviderError as exc:
                error = exc.code
                continue
            row.provider = result.provider
            row.model = model_name(client) if result.provider == client.provider else None
            row.result = result_of(result)
            return _finish(session, row)
        return _finish(session, row, error=error)


def _finish(session: Session, row: db.NlpInterpretation, error: str | None = None) -> db.JobStatus:
    row.status = db.JobStatus.FAILED if error else db.JobStatus.SUCCEEDED
    row.error = error
    row.finished_at = datetime.now(UTC)
    session.commit()
    return row.status
