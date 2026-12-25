"""A term's dashboard: indicators of its published version, room use, teacher loads and
the state of its scenarios. Computed on read (solver.metrics), never stored."""

import uuid
from dataclasses import asdict

from fastapi import APIRouter
from sqlalchemy import select

from app.db import models as db
from app.errors import PROBLEM_RESPONSES
from app.routers.deps import EstablishmentDep, SessionDep
from app.routers.scenarios import comparison, published_version
from app.routers.solves import _reap
from app.routers.terms import get_term
from app.routers.versions import _summary as version_summary
from app.routers.versions import assignments_of
from app.schemas import (
    Dashboard,
    DashboardScenario,
    IndicatorValue,
    SlotUseRead,
    TeacherLoadRead,
    VersionSummary,
)
from solver.metrics import INDICATORS, Verdict, metrics, room_use, teacher_loads
from solver.models import Instance

router = APIRouter(
    prefix="/establishments/{establishment_id}/terms/{term_id}/dashboard",
    tags=["dashboard"],
    responses=PROBLEM_RESPONSES,
)


@router.get(
    "",
    summary="A term's dashboard",
    description="Indicators of the published version (the same as the scenarios'), rooms "
    "used per slot, each teacher's week, and each scenario against its control. Without a "
    "published version: no indicators, only the scenarios.",
)
def read_dashboard(
    term_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> Dashboard:
    _reap(session, establishment.id)
    term = get_term(session, establishment, term_id)
    published = published_version(session, term.id)
    reference = None
    indicators, rooms, teachers = [], [], []
    if published is not None:
        instance = Instance.model_validate(published.instance_snapshot)
        items = assignments_of(session, published.id)
        reference = metrics(instance, items)
        indicators = [
            IndicatorValue(indicator=name, value=float(getattr(reference, name)))
            for name, _ in INDICATORS
        ]
        rooms = [SlotUseRead.model_validate(asdict(u)) for u in room_use(instance, items)]
        teachers = [
            TeacherLoadRead.model_validate(asdict(t)) for t in teacher_loads(instance, items)
        ]
    scenarios = []
    for scenario in session.scalars(
        select(db.Scenario).where(db.Scenario.term_id == term.id).order_by(db.Scenario.created_at)
    ):
        result = comparison(session, scenario, published, reference)
        verdicts = [d.verdict for d in result.deltas]
        scenarios.append(
            DashboardScenario(
                id=scenario.id,
                name=scenario.name,
                change_count=len(scenario.changes),
                stale=result.stale,
                feasible=result.feasible,
                ready=result.ready,
                better=verdicts.count(Verdict.BETTER),
                worse=verdicts.count(Verdict.WORSE),
            )
        )
    return Dashboard(
        term_id=term.id,
        version=VersionSummary.model_validate(version_summary(published)) if published else None,
        indicators=indicators,
        room_use=rooms,
        teacher_loads=teachers,
        scenarios=scenarios,
    )
