"""Constraints typed in natural language (phase D, item 2; docs/decisions.md).

A sentence becomes changes to confirm and questions, never a timetable and never applied
here. The rules answer in the request; a sentence they leave goes to a language model in a
job (202, then read the interpretation until it is done). Admins only, the journal too.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select

from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, conflict, not_found, unprocessable
from app.nlp_jobs import InstanceUnavailableError, clients, instance_for, purge, result_of
from app.routers.deps import AdminEstablishmentDep, CurrentUserDep, SessionDep
from app.routers.solves import RedisDep
from app.routers.terms import get_term
from app.schemas import (
    NlpDecisions,
    NlpInterpretationRead,
    NlpInterpretCreate,
    NlpSettings,
    NlpSettingsUpdate,
)
from app.worker_presence import NLP_QUEUE, presence_cache
from nlp import rules
from nlp.models import Target

router = APIRouter(
    prefix="/establishments/{establishment_id}/nlp", tags=["nlp"], responses=PROBLEM_RESPONSES
)

NlpDispatcher = Callable[[uuid.UUID], None]


def dispatch_nlp(interpretation_id: uuid.UUID) -> None:
    from worker.tasks import nlp_task

    nlp_task.apply_async(args=[str(interpretation_id)])


def get_nlp_dispatcher() -> NlpDispatcher:
    return dispatch_nlp


def get_nlp_presence(client: RedisDep) -> Callable[[], bool]:
    """Whether a worker reads the "nlp" queue (heartbeats, cached a few seconds)."""
    return lambda: presence_cache.has_consumer(client, NLP_QUEUE)


NlpDispatcherDep = Annotated[NlpDispatcher, Depends(get_nlp_dispatcher)]
NlpPresenceDep = Annotated[Callable[[], bool], Depends(get_nlp_presence)]


def _get(
    session: SessionDep, establishment: db.Establishment, interpretation_id: uuid.UUID
) -> db.NlpInterpretation:
    row = session.get(db.NlpInterpretation, interpretation_id)
    if row is None or row.establishment_id != establishment.id:
        raise not_found("interpretation", str(interpretation_id))
    return row


def _finish(row: db.NlpInterpretation, error: str | None = None) -> None:
    row.status = db.JobStatus.FAILED if error else db.JobStatus.SUCCEEDED
    row.error = error
    row.finished_at = datetime.now(UTC)


@router.post(
    "/interpretations",
    summary="Read a sentence: changes to confirm and questions",
    description="French, Arabic or Tunisian darija (Arabic or Latin letters). The rules "
    "answer at once (200). A sentence they leave goes to a language model in a job (202, "
    "`queued`): read the interpretation until it is `succeeded` or `failed`. Without a model "
    "or a worker for it: 200, `failed` with `no_model` or `no_worker` (use the form). "
    "Nothing is applied: confirm each change on the page, then record the decisions.",
    responses={202: {"description": "Queued for a language model"}},
)
def interpret(
    body: NlpInterpretCreate,
    establishment: AdminEstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
    dispatch: NlpDispatcherDep,
    has_worker: NlpPresenceDep,
    response: Response,
) -> NlpInterpretationRead:
    settings = get_settings()
    if body.scenario_id is not None and body.term_id is not None:
        get_term(session, establishment, body.term_id)
        scenario = session.get(db.Scenario, body.scenario_id)
        if scenario is None or scenario.term_id != body.term_id:
            raise not_found("scenario", str(body.scenario_id))
    purge(session, establishment.id, settings.nlp_journal_days)
    row = db.NlpInterpretation(
        establishment_id=establishment.id,
        created_by=user.id,
        target=body.target,
        term_id=body.term_id,
        scenario_id=body.scenario_id,
        sentence=body.sentence,
        status=db.JobStatus.QUEUED,
    )
    session.add(row)
    try:
        instance = instance_for(session, row)
    except InstanceUnavailableError as exc:
        message = "the data cannot be read yet (a time grid and valid data are needed)"
        raise unprocessable(message, []) from exc
    target: Target = body.target.value
    result = rules.read(body.sentence, instance, target)
    if result is not None:
        row.provider = "rules"
        row.result = result_of(result)
        _finish(row)
    elif not clients(settings, establishment):
        _finish(row, "no_model")
    elif not has_worker():
        _finish(row, "no_worker")
    session.commit()
    if row.status is db.JobStatus.QUEUED:
        dispatch(row.id)
        response.status_code = status.HTTP_202_ACCEPTED
    return NlpInterpretationRead.model_validate(row)


@router.get("/interpretations/{interpretation_id}", summary="Get an interpretation")
def read_interpretation(
    interpretation_id: uuid.UUID, establishment: AdminEstablishmentDep, session: SessionDep
) -> NlpInterpretationRead:
    return NlpInterpretationRead.model_validate(_get(session, establishment, interpretation_id))


@router.put(
    "/interpretations/{interpretation_id}/decisions",
    summary="Record what the admin did with each change",
    description="One decision per change of the result, in order: accepted, corrected "
    "(changed in the form before saving) or refused. For the journal only.",
)
def record_decisions(
    interpretation_id: uuid.UUID,
    body: NlpDecisions,
    establishment: AdminEstablishmentDep,
    session: SessionDep,
) -> NlpInterpretationRead:
    row = _get(session, establishment, interpretation_id)
    changes = (row.result or {}).get("changes", [])
    if row.status is not db.JobStatus.SUCCEEDED:
        raise conflict("the interpretation is not done", [])
    if len(body.decisions) != len(changes):
        raise unprocessable(f"{len(changes)} decisions expected, one per change", [])
    row.decisions = list(body.decisions)
    session.commit()
    return NlpInterpretationRead.model_validate(row)


@router.get(
    "/interpretations",
    summary="The journal: latest sentences first",
    description=f"Kept {get_settings().nlp_journal_days} days by default (NLP_JOURNAL_DAYS).",
)
def list_interpretations(
    establishment: AdminEstablishmentDep, session: SessionDep, limit: int = 50
) -> list[NlpInterpretationRead]:
    rows = session.scalars(
        select(db.NlpInterpretation)
        .where(db.NlpInterpretation.establishment_id == establishment.id)
        .order_by(db.NlpInterpretation.created_at.desc())
        .limit(max(1, min(limit, 200)))
    )
    return [NlpInterpretationRead.model_validate(r) for r in rows]


def _settings(establishment: db.Establishment) -> NlpSettings:
    settings = get_settings()
    return NlpSettings(
        online_allowed=establishment.nlp_online_allowed,
        local_model=settings.nlp_ollama_model if settings.nlp_ollama_url else None,
        online_model=settings.nlp_groq_model if settings.groq_api_key.get_secret_value() else None,
    )


@router.get("/settings", summary="Models available, and whether an online one is allowed")
def read_nlp_settings(establishment: AdminEstablishmentDep) -> NlpSettings:
    return _settings(establishment)


@router.put("/settings", summary="Allow or forbid an online model")
def update_nlp_settings(
    body: NlpSettingsUpdate, establishment: AdminEstablishmentDep, session: SessionDep
) -> NlpSettings:
    establishment.nlp_online_allowed = body.online_allowed
    session.commit()
    return _settings(establishment)
