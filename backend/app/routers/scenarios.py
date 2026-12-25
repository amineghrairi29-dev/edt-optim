"""What-if scenarios of a term: a frozen base (a version's data) and named changes.

A scenario is solved like any data, but never alone: it is compared with its control, the
same base without the changes, solved with the same duration and seed. The control is
solved once per base and duration, then reused. The term's published version is shown
beside, for information only: a re-solved timetable is not comparable with a published
one (other run, manual edits).
"""

import hashlib
import json
import uuid
from typing import Any

from fastapi import APIRouter, Response, status
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import models as db
from app.errors import (
    PROBLEM_RESPONSES,
    ApiError,
    ErrorItem,
    conflict,
    not_found,
    unprocessable,
    validation_items,
)
from app.routers.deps import CurrentUserDep, EstablishmentDep, SessionDep
from app.routers.solves import DispatcherDep, _already_active, _reap
from app.routers.solves import _read as read_run
from app.routers.solves import _summary as run_summary
from app.routers.terms import get_term
from app.routers.versions import assignments_of
from app.schemas import (
    ChangeIssueRead,
    Diagnosis,
    IndicatorDelta,
    ScenarioComparison,
    ScenarioCreate,
    ScenarioRead,
    ScenarioSolves,
    ScenarioSummary,
    ScenarioUpdate,
    SolveRequest,
    SolveRunSummary,
)
from app.solves import TERMINAL
from solver.metrics import Metrics, compare, metrics
from solver.models import Instance
from solver.result import Assignment
from solver.scenario import CHANGES, Change, apply_changes

router = APIRouter(
    prefix="/establishments/{establishment_id}/terms/{term_id}/scenarios",
    tags=["scenarios"],
    responses=PROBLEM_RESPONSES,
)

# A control that failed or was cancelled is not reused: it is solved again.
_REUSABLE = (db.JobStatus.QUEUED, db.JobStatus.RUNNING, db.JobStatus.SUCCEEDED)


def digest(snapshot: dict[str, Any]) -> str:
    """Of a frozen base: two scenarios of the same version share their control."""
    text = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def _dump(changes: list[Change]) -> list[dict[str, Any]]:
    return [c.model_dump(mode="json", exclude_none=True) for c in changes]


def _get(
    session: Session,
    establishment: db.Establishment,
    term_id: uuid.UUID,
    scenario_id: uuid.UUID,
) -> db.Scenario:
    scenario = session.get(db.Scenario, scenario_id)
    if (
        scenario is None
        or scenario.establishment_id != establishment.id
        or scenario.term_id != term_id
    ):
        raise not_found("scenario", str(scenario_id))
    return scenario


def _latest_run(session: Session, scenario: db.Scenario) -> db.SolveRun | None:
    return session.scalar(
        select(db.SolveRun)
        .where(db.SolveRun.scenario_id == scenario.id, db.SolveRun.kind == db.RunKind.SCENARIO)
        .order_by(db.SolveRun.created_at.desc())
        .limit(1)
    )


def _same_settings(run: db.SolveRun, params: dict[str, Any], mode: str) -> bool:
    return (
        run.params.get("time_limit_s") == params["time_limit_s"]
        and run.params.get("seed") == params["seed"]
        and run.requested_mode == mode
    )


def _control_of(
    session: Session,
    establishment_id: uuid.UUID,
    base_digest: str,
    params: dict[str, Any],
    mode: str,
) -> db.SolveRun | None:
    """The latest control of this base solved (or being solved) with these settings."""
    runs = session.scalars(
        select(db.SolveRun)
        .where(
            db.SolveRun.establishment_id == establishment_id,
            db.SolveRun.kind == db.RunKind.CONTROL,
            db.SolveRun.base_digest == base_digest,
            db.SolveRun.job_status.in_(_REUSABLE),
        )
        .order_by(db.SolveRun.created_at.desc())
    )
    return next((r for r in runs if _same_settings(r, params, mode)), None)


def _summary(session: Session, scenario: db.Scenario) -> dict[str, Any]:
    run = _latest_run(session, scenario)
    creator = session.get(db.User, scenario.created_by) if scenario.created_by else None
    return {
        "id": scenario.id,
        "term_id": scenario.term_id,
        "name": scenario.name,
        "base_version_id": scenario.base_version_id,
        "base_version_number": scenario.base_version_number,
        "change_count": len(scenario.changes),
        "created_by": creator.name if creator else None,
        "created_at": scenario.created_at,
        "updated_at": scenario.updated_at,
        "latest_run": SolveRunSummary.model_validate(run_summary(run)) if run else None,
        "stale": run is not None and run.scenario_changes != scenario.changes,
    }


def _read(session: Session, scenario: db.Scenario) -> ScenarioRead:
    data, issues = apply_changes(scenario.base_snapshot, CHANGES.validate_python(scenario.changes))
    try:
        Instance.model_validate(data)
        errors: list[ErrorItem] = []
    except ValidationError as exc:
        errors = validation_items(exc, data)
    return ScenarioRead.model_validate(
        {
            **_summary(session, scenario),
            "changes": scenario.changes,
            "issues": [
                ChangeIssueRead(index=i.index, code=i.code, message=i.message) for i in issues
            ],
            "errors": errors,
        }
    )


def _base(
    session: Session, establishment: db.Establishment, term: db.Term, version_id: uuid.UUID | None
) -> db.TimetableVersion:
    if version_id is not None:
        version = session.get(db.TimetableVersion, version_id)
        if (
            version is None
            or version.establishment_id != establishment.id
            or (version.term_id != term.id)
        ):
            raise not_found("version", str(version_id))
        return version
    published = session.scalar(
        select(db.TimetableVersion).where(
            db.TimetableVersion.term_id == term.id,
            db.TimetableVersion.status == db.VersionStatus.PUBLISHED,
        )
    )
    if published is None:
        message = "this term has no published version: choose the version to start from"
        raise conflict(
            message,
            [
                ErrorItem(
                    code="no_published_version", message=message, entity="term", id=str(term.id)
                )
            ],
        )
    return published


# --- routes ----------------------------------------------------------------------------


@router.get("", summary="List a term's scenarios (latest first)")
def list_scenarios(
    term_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> list[ScenarioSummary]:
    term = get_term(session, establishment, term_id)
    rows = session.scalars(
        select(db.Scenario)
        .where(db.Scenario.term_id == term.id)
        .order_by(db.Scenario.created_at.desc())
    )
    return [ScenarioSummary.model_validate(_summary(session, s)) for s in rows]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a scenario",
    description="Copies the data of a version of the term (the published one by default; "
    "409 `no_published_version` if there is none): the copy is frozen, neither the version "
    "nor the establishment's data change. Changes that cannot apply are reported in "
    "`issues`, an invalid result in `errors`: the scenario is kept, to be fixed.",
)
def create_scenario(
    term_id: uuid.UUID,
    body: ScenarioCreate,
    establishment: EstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
) -> ScenarioRead:
    term = get_term(session, establishment, term_id)
    version = _base(session, establishment, term, body.base_version_id)
    scenario = db.Scenario(
        establishment_id=establishment.id,
        term_id=term.id,
        name=body.name,
        base_version_id=version.id,
        base_version_number=version.number,
        base_snapshot=version.instance_snapshot,
        base_digest=digest(version.instance_snapshot),
        changes=_dump(body.changes),
        created_by=user.id,
    )
    session.add(scenario)
    session.commit()
    response.headers["Location"] = (
        f"/establishments/{establishment.id}/terms/{term.id}/scenarios/{scenario.id}"
    )
    return _read(session, scenario)


@router.get("/{scenario_id}", summary="Get a scenario: changes, issues, last solve")
def read_scenario(
    term_id: uuid.UUID, scenario_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> ScenarioRead:
    return _read(session, _get(session, establishment, term_id, scenario_id))


@router.patch(
    "/{scenario_id}",
    summary="Rename a scenario or change its changes",
    description="Earlier solves are kept; once the changes differ from those they were "
    "solved with, they are marked obsolete (`stale`).",
)
def update_scenario(
    term_id: uuid.UUID,
    scenario_id: uuid.UUID,
    body: ScenarioUpdate,
    establishment: EstablishmentDep,
    session: SessionDep,
) -> ScenarioRead:
    scenario = _get(session, establishment, term_id, scenario_id)
    if body.name is not None:
        scenario.name = body.name
    if body.changes is not None:
        scenario.changes = _dump(body.changes)
    session.commit()
    return _read(session, scenario)


@router.delete(
    "/{scenario_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a scenario and its solves",
    description="409 `solve_in_progress` while one of its solves is queued or running. "
    "Drafts made from it are kept.",
)
def delete_scenario(
    term_id: uuid.UUID, scenario_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> None:
    scenario = _get(session, establishment, term_id, scenario_id)
    run = _latest_run(session, scenario)
    if run is not None and run.job_status in db.ACTIVE_JOB_STATUSES:
        raise _already_active(run.id, run.job_status)
    session.delete(scenario)
    session.commit()


@router.post(
    "/{scenario_id}/solves",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Solve a scenario (and its control)",
    description="Validates the base with its changes (422: the changes that cannot apply, "
    "then the instance's problems), then sends the scenario to the worker. Its control "
    "(the base without changes, same duration, seed and mode) is reused if it exists, else "
    "sent first. At most one queued or running solve per establishment, scenario or not "
    "(409); the control does not count.",
    responses={503: {"description": "Task queue unreachable"}},
)
def solve_scenario(
    term_id: uuid.UUID,
    scenario_id: uuid.UUID,
    body: SolveRequest,
    establishment: EstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
    dispatch: DispatcherDep,
) -> ScenarioSolves:
    _reap(session, establishment.id)
    scenario = _get(session, establishment, term_id, scenario_id)
    data, issues = apply_changes(scenario.base_snapshot, CHANGES.validate_python(scenario.changes))
    if issues:
        raise unprocessable(
            "some changes cannot apply to the scenario's base",
            [
                ErrorItem(code=i.code.value, message=i.message, loc=["changes", i.index])
                for i in issues
            ],
        )
    try:
        instance = Instance.model_validate(data)
    except ValidationError as exc:
        raise unprocessable(
            "the scenario is not a valid instance", validation_items(exc, data)
        ) from exc

    active = session.scalar(
        select(db.SolveRun).where(
            db.SolveRun.establishment_id == establishment.id,
            db.SolveRun.job_status.in_(db.ACTIVE_JOB_STATUSES),
            db.SolveRun.kind != db.RunKind.CONTROL,
        )
    )
    if active is not None:
        raise _already_active(active.id, active.job_status)

    params = {
        "time_limit_s": body.time_limit_s,
        "seed": body.seed,
        "num_workers": get_settings().solver_num_workers,
    }
    control = _control_of(session, establishment.id, scenario.base_digest, params, body.mode)
    reused = control is not None
    if control is None:
        base = Instance.model_validate(scenario.base_snapshot)
        control = db.SolveRun(
            establishment_id=establishment.id,
            kind=db.RunKind.CONTROL,
            base_digest=scenario.base_digest,
            job_status=db.JobStatus.QUEUED,
            params=params,
            requested_mode=body.mode,
            instance_snapshot=base.model_dump(mode="json"),
            created_by=user.id,
        )
        session.add(control)
    run = db.SolveRun(
        establishment_id=establishment.id,
        kind=db.RunKind.SCENARIO,
        scenario_id=scenario.id,
        scenario_changes=scenario.changes,
        base_digest=scenario.base_digest,
        job_status=db.JobStatus.QUEUED,
        params=params,
        requested_mode=body.mode,
        instance_snapshot=instance.model_dump(mode="json"),
        created_by=user.id,
    )
    session.add(run)
    try:
        session.commit()
    except IntegrityError as exc:  # another request won the race (unique partial index)
        session.rollback()
        raise _already_active(None, db.JobStatus.QUEUED) from exc

    sent = [run] if reused else [control, run]
    try:
        for r in sent:
            dispatch(r.id, body.time_limit_s)
    except Exception as exc:
        for r in sent:
            if r.job_status is db.JobStatus.QUEUED:
                r.job_status = db.JobStatus.FAILED
                r.error = "the task queue is not reachable"
                r.finished_at = func.now()
        session.commit()
        raise ApiError(
            503, "queue-unavailable", "Service unavailable", "the task queue is not reachable"
        ) from exc
    return ScenarioSolves(scenario=read_run(run), control=read_run(control), control_reused=reused)


def _metrics_of_run(session: Session, run: db.SolveRun | None) -> Metrics | None:
    if (
        run is None
        or run.job_status not in TERMINAL
        or not (run.status and run.status.has_solution)
    ):
        return None
    rows = session.scalars(select(db.Assignment).where(db.Assignment.solve_run_id == run.id))
    items = [
        Assignment(
            lesson_id=r.lesson_id,
            session_index=r.session_index,
            day=r.day,
            start_period=r.start_period,
            room_id=r.room_id,
            week=r.week,
        )
        for r in rows
    ]
    return metrics(Instance.model_validate(run.instance_snapshot), items)


@router.get(
    "/{scenario_id}/comparison",
    summary="Compare a scenario with its control",
    description="The last solve of the scenario against its control (same base, same "
    "duration): a relative difference under the noise threshold (configurable, "
    "`SCENARIO_NOISE_THRESHOLD`) is `not_significant`. The term's published version is "
    "given beside, for information, never compared. Without a timetable: the diagnosis.",
)
def compare_scenario(
    term_id: uuid.UUID, scenario_id: uuid.UUID, establishment: EstablishmentDep, session: SessionDep
) -> ScenarioComparison:
    _reap(session, establishment.id)
    scenario = _get(session, establishment, term_id, scenario_id)
    published = published_version(session, scenario.term_id)
    return comparison(session, scenario, published, version_metrics(session, published))


def published_version(session: Session, term_id: uuid.UUID) -> db.TimetableVersion | None:
    return session.scalar(
        select(db.TimetableVersion).where(
            db.TimetableVersion.term_id == term_id,
            db.TimetableVersion.status == db.VersionStatus.PUBLISHED,
        )
    )


def version_metrics(session: Session, version: db.TimetableVersion | None) -> Metrics | None:
    if version is None:
        return None
    instance = Instance.model_validate(version.instance_snapshot)
    return metrics(instance, assignments_of(session, version.id))


def comparison(
    session: Session,
    scenario: db.Scenario,
    published: db.TimetableVersion | None,
    reference: Metrics | None,
) -> ScenarioComparison:
    """The scenario's last solve against its control; ``reference``: the published one's."""
    run = _latest_run(session, scenario)
    control = (
        _control_of(
            session, scenario.establishment_id, scenario.base_digest, run.params, run.requested_mode
        )
        if run is not None
        else None
    )
    threshold = get_settings().scenario_noise_threshold
    ours, theirs = _metrics_of_run(session, run), _metrics_of_run(session, control)
    deltas = []
    if ours is not None and theirs is not None:
        deltas = [
            IndicatorDelta(
                indicator=d.indicator,
                control=d.control,
                scenario=d.scenario,
                relative=d.relative,
                verdict=d.verdict,
                published=float(getattr(reference, d.indicator)) if reference else None,
            )
            for d in compare(theirs, ours, threshold)
        ]
    finished = run is not None and run.job_status in TERMINAL and run.status is not None
    return ScenarioComparison(
        scenario_run_id=run.id if run else None,
        control_run_id=control.id if control else None,
        ready=bool(deltas),
        feasible=bool(run.status.has_solution) if finished and run and run.status else None,
        stale=run is not None and run.scenario_changes != scenario.changes,
        threshold=threshold,
        deltas=deltas,
        published_version_id=published.id if published else None,
        published_version_number=published.number if published else None,
        diagnosis=Diagnosis.model_validate(run.diagnosis) if run and run.diagnosis else None,
    )
