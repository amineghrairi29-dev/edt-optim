"""Timetable versions: drafts, publication, manual edits, changes between two versions.

A version keeps its own copy of the Instance and of its sessions. A published or archived
version never changes and is never deleted: it is revised as a new draft. Readers see the
published and archived versions only; a draft is unknown to them (404).
"""

import uuid
from collections.abc import Iterable, Sequence
from typing import Any

from fastapi import APIRouter, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, conflict, not_found
from app.mapping import instance_data
from app.routers.deps import CurrentUserDep, EstablishmentDep, MembershipDep, SessionDep
from app.routers.terms import get_term
from app.schemas import (
    EditPreview,
    EditRead,
    EditRequest,
    EditResult,
    PublishRequest,
    VersionCreate,
    VersionDiff,
    VersionRead,
    VersionSummary,
)
from app.versions.diff import diff, for_group, for_teacher
from app.versions.edits import (
    Applied,
    Edit,
    EditError,
    EditKind,
    apply_edit,
    effect,
    new_violations,
    score_summary,
)
from solver.models import Instance
from solver.result import Assignment, ScoreReport, SolveStatus
from solver.scenario import CHANGES, describe, pending_changes
from solver.score import score
from solver.verify import Violation, verify

router = APIRouter(
    prefix="/establishments/{establishment_id}/versions",
    tags=["versions"],
    responses=PROBLEM_RESPONSES,
)

VISIBLE_TO_READERS = (db.VersionStatus.PUBLISHED, db.VersionStatus.ARCHIVED)
_SOLVED = (SolveStatus.OPTIMAL, SolveStatus.FEASIBLE)


# --- helpers ---------------------------------------------------------------------------


def _summary(version: db.TimetableVersion) -> dict[str, Any]:
    return {
        "id": version.id,
        "term_id": version.term_id,
        "number": version.number,
        "status": version.status,
        "revision": version.revision,
        "source_run_id": version.source_run_id,
        "parent_version_id": version.parent_version_id,
        "note": version.note,
        "created_by": version.creator.name if version.creator else None,
        "created_at": version.created_at,
        "published_by": version.publisher.name if version.publisher else None,
        "published_at": version.published_at,
        "score_total": version.score["total"],
        "weeks": version.score.get("weeks", 1),
        "from_scenario": bool(version.scenario_changes),
    }


def _read(version: db.TimetableVersion) -> VersionRead:
    return VersionRead.model_validate(
        {
            **_summary(version),
            "score": version.score,
            "scenario_changes": version.scenario_changes or [],
        }
    )


def get_version(
    session: Session,
    establishment: db.Establishment,
    membership: db.Membership,
    version_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> db.TimetableVersion:
    """The version (404 if unknown, of another establishment, or a draft for a reader)."""
    lock = {"of": db.TimetableVersion} if for_update else None  # not the joined users
    version = session.get(db.TimetableVersion, version_id, with_for_update=lock)
    if (
        version is None
        or version.establishment_id != establishment.id
        or (membership.role is not db.Role.ADMIN and version.status not in VISIBLE_TO_READERS)
    ):
        raise not_found("version", str(version_id))
    return version


def _require_draft(version: db.TimetableVersion) -> None:
    if version.status is not db.VersionStatus.DRAFT:
        message = f"version {version.number} is {version.status.value}: only a draft changes"
        raise conflict(
            message,
            [
                ErrorItem(
                    code="version_not_draft", message=message, entity="version", id=str(version.id)
                )
            ],
        )


def assignments_of(session: Session, version_id: uuid.UUID) -> list[Assignment]:
    rows = session.scalars(
        select(db.VersionAssignment)
        .where(db.VersionAssignment.version_id == version_id)
        .order_by(db.VersionAssignment.lesson_id, db.VersionAssignment.session_index)
    )
    return [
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


def _store_assignments(
    session: Session, version_id: uuid.UUID, items: Iterable[Assignment]
) -> None:
    session.add_all(
        db.VersionAssignment(
            version_id=version_id,
            lesson_id=a.lesson_id,
            session_index=a.session_index,
            day=a.day,
            start_period=a.start_period,
            room_id=a.room_id,
            week=a.week,
        )
        for a in items
    )


def violation_items(violations: Sequence[Violation]) -> list[ErrorItem]:
    return [ErrorItem(code=v.kind.value.lower(), message=v.message) for v in violations]


def _has_conflicts(violations: Sequence[Violation]) -> ApiError:
    message = f"the timetable breaks {len(violations)} hard constraint(s)"
    return conflict(message, violation_items(violations))


# --- routes ----------------------------------------------------------------------------


@router.get(
    "",
    summary="List versions (by term, latest first)",
    description="Readers see the published and archived versions only.",
)
def list_versions(
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
    term_id: uuid.UUID | None = None,
) -> list[VersionSummary]:
    query = select(db.TimetableVersion).where(
        db.TimetableVersion.establishment_id == establishment.id
    )
    if term_id is not None:
        query = query.where(db.TimetableVersion.term_id == term_id)
    if membership.role is not db.Role.ADMIN:
        query = query.where(db.TimetableVersion.status.in_(VISIBLE_TO_READERS))
    rows = session.scalars(
        query.order_by(db.TimetableVersion.term_id, db.TimetableVersion.number.desc())
    )
    return [VersionSummary.model_validate(_summary(v)) for v in rows]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft",
    description="From a finished solve that found a timetable (`run_id` and `term_id`), or "
    "as a copy of a version (`from_version_id`: revise a published version). The draft "
    "keeps its own copy of the data and of the sessions, checked again by the verifier.",
)
def create_version(
    body: VersionCreate,
    establishment: EstablishmentDep,
    user: CurrentUserDep,
    session: SessionDep,
    response: Response,
) -> VersionRead:
    parent: db.TimetableVersion | None = None
    depends_on: list[dict[str, Any]] | None = None  # changes of a scenario
    if body.run_id is not None:
        run = session.get(db.SolveRun, body.run_id)
        if run is None or run.establishment_id != establishment.id:
            raise not_found("solve", str(body.run_id))
        if run.status not in _SOLVED:
            message = "this solve has no timetable"
            raise conflict(
                message,
                [
                    ErrorItem(
                        code="run_without_timetable",
                        message=message,
                        entity="solve",
                        id=str(run.id),
                    )
                ],
            )
        snapshot = run.instance_snapshot
        depends_on = run.scenario_changes if run.kind is db.RunKind.SCENARIO else None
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
    else:
        assert body.from_version_id is not None
        parent = session.get(db.TimetableVersion, body.from_version_id)
        if parent is None or parent.establishment_id != establishment.id:
            raise not_found("version", str(body.from_version_id))
        snapshot = parent.instance_snapshot
        depends_on = parent.scenario_changes
        items = assignments_of(session, parent.id)

    term_id = body.term_id or (parent.term_id if parent else None)
    assert term_id is not None
    # Locked: numbers are given one at a time in a term.
    term = get_term(session, establishment, term_id)
    session.refresh(term, with_for_update=True)

    instance = Instance.model_validate(snapshot)
    if violations := verify(instance, items):
        raise _has_conflicts(violations)
    number = session.scalar(
        select(func.coalesce(func.max(db.TimetableVersion.number), 0)).where(
            db.TimetableVersion.term_id == term.id
        )
    )
    version = db.TimetableVersion(
        establishment_id=establishment.id,
        term_id=term.id,
        number=(number or 0) + 1,
        status=db.VersionStatus.DRAFT,
        source_run_id=body.run_id if body.run_id else (parent.source_run_id if parent else None),
        parent_version_id=parent.id if parent else None,
        instance_snapshot=snapshot,
        scenario_changes=depends_on or None,
        score=score(instance, items).model_dump(mode="json"),
        note=body.note,
        created_by=user.id,
    )
    session.add(version)
    session.flush()
    _store_assignments(session, version.id, items)
    session.commit()
    response.headers["Location"] = f"/establishments/{establishment.id}/versions/{version.id}"
    return _read(version)


@router.get("/{version_id}", summary="Get a version: status, score")
def read_version(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> VersionRead:
    return _read(get_version(session, establishment, membership, version_id))


@router.get("/{version_id}/assignments", summary="Placed sessions of a version")
def read_version_assignments(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> list[Assignment]:
    version = get_version(session, establishment, membership, version_id)
    return assignments_of(session, version.id)


@router.get(
    "/{version_id}/instance",
    summary="Data of a version (its copy)",
    description="The Instance the version's sessions refer to: the solve's snapshot, with "
    "the teacher changes made on the version.",
)
def read_version_instance(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> Instance:
    version = get_version(session, establishment, membership, version_id)
    return Instance.model_validate(version.instance_snapshot)


@router.delete(
    "/{version_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a draft",
    description="Only a draft: a published or archived version is never deleted (409 "
    "`version_not_draft`). Its edit log is kept.",
)
def delete_version(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> None:
    version = get_version(session, establishment, membership, version_id, for_update=True)
    _require_draft(version)
    session.delete(version)
    session.commit()


@router.post(
    "/{version_id}/publish",
    summary="Publish a draft",
    description="Admins only. The term's published version, if any, becomes archived: one "
    "published version per term. `expected_published_id` is the published version the user "
    "saw: if another one was published since, 409 `published_changed` and nothing changes. "
    "The verifier checks the version again first (409 with its violations). A version made "
    "from a scenario depends on its changes: those not true of the establishment's data are "
    "listed (409 `scenario_changes_pending`, one item per change) until "
    "`confirm_scenario_changes` is sent.",
)
def publish_version(
    version_id: uuid.UUID,
    body: PublishRequest,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    user: CurrentUserDep,
    session: SessionDep,
) -> VersionRead:
    version = get_version(session, establishment, membership, version_id)
    # The term row is the lock: publications of one term happen one at a time.
    term = get_term(session, establishment, version.term_id)
    session.refresh(term, with_for_update=True)
    session.refresh(version)
    _require_draft(version)
    current = session.scalar(
        select(db.TimetableVersion).where(
            db.TimetableVersion.term_id == term.id,
            db.TimetableVersion.status == db.VersionStatus.PUBLISHED,
        )
    )
    if (current.id if current else None) != body.expected_published_id:
        message = "another version was published in this term meanwhile"
        raise conflict(
            message,
            [
                ErrorItem(
                    code="published_changed",
                    message=message,
                    entity="version",
                    id=str(current.id) if current else None,
                )
            ],
        )
    if version.scenario_changes and not body.confirm_scenario_changes:
        _check_scenario_changes(session, establishment, version)
    instance = Instance.model_validate(version.instance_snapshot)
    if violations := verify(instance, assignments_of(session, version.id)):
        raise _has_conflicts(violations)
    if current is not None:
        current.status = db.VersionStatus.ARCHIVED
        session.flush()  # before the new one: the unique index allows one published
    version.status = db.VersionStatus.PUBLISHED
    version.published_by = user.id
    version.published_at = func.clock_timestamp()  # distinct within a transaction too
    try:
        session.commit()
    except IntegrityError as exc:  # a concurrent publication won the race
        session.rollback()
        message = "another version was published in this term meanwhile"
        raise conflict(message, [ErrorItem(code="published_changed", message=message)]) from exc
    session.refresh(version)
    return _read(version)


def _check_scenario_changes(
    session: Session, establishment: db.Establishment, version: db.TimetableVersion
) -> None:
    """409 if the version depends on scenario changes absent from the data (a room added
    in the scenario only, say): publishing it needs an explicit confirmation."""
    changes = CHANGES.validate_python(version.scenario_changes)
    pending = pending_changes(instance_data(session, establishment), changes)
    if pending:
        raise conflict(
            "this version depends on scenario changes that are not in the data",
            [
                ErrorItem(
                    code="scenario_changes_pending",
                    message=describe(changes[i]),
                    entity="change",
                    id=str(i),
                )
                for i in pending
            ],
        )


# --- manual edits ----------------------------------------------------------------------


def _prepare(
    session: Session, version: db.TimetableVersion, edit: Edit
) -> tuple[Instance, list[Assignment], ScoreReport, Applied, list[Violation]]:
    instance = Instance.model_validate(version.instance_snapshot)
    items = assignments_of(session, version.id)
    try:
        applied = apply_edit(instance, items, edit)
    except EditError as exc:
        raise ApiError(
            422,
            "invalid-edit",
            "Invalid edit",
            str(exc),
            [ErrorItem(code=exc.code, message=str(exc))],
        ) from exc
    report = ScoreReport.model_validate(version.score)
    return instance, items, report, applied, new_violations(instance, items, applied)


@router.post(
    "/{version_id}/edits/preview",
    summary="What an edit of a draft would do",
    description="Nothing is written. Refused (`allowed` false) if the verifier finds a new "
    "hard-constraint violation (conflict of a teacher, a group or a room, an unavailable "
    "slot of the new teacher...); otherwise the effect on the score, computed by the "
    "independent scorer: change per criterion, and the audiences concerned.",
)
def preview_edit(
    version_id: uuid.UUID,
    body: Edit,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> EditPreview:
    version = get_version(session, establishment, membership, version_id)
    _require_draft(version)
    instance, _, report, applied, violations = _prepare(session, version, body)
    if violations:
        return EditPreview(allowed=False, violations=violation_items(violations), effect=None)
    _, change = effect(instance, report, applied, body.lesson_id)
    return EditPreview(allowed=True, violations=[], effect=change)


@router.post(
    "/{version_id}/edits",
    status_code=status.HTTP_201_CREATED,
    summary="Edit a draft",
    description="Move a session (day, start, week, room), change its room, or change the "
    "teacher of its lesson. `revision` is the draft's revision as read: if it changed "
    "since, 409 `stale_revision` and nothing is written. A new hard-constraint violation: "
    "409 with the violations, nothing written. Every edit is logged with the scores "
    "before and after.",
)
def edit_version(
    version_id: uuid.UUID,
    body: EditRequest,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    user: CurrentUserDep,
    session: SessionDep,
) -> EditResult:
    version = get_version(session, establishment, membership, version_id)
    _require_draft(version)
    if body.revision != version.revision:
        raise _stale(version)
    edit = Edit.model_validate(body.model_dump(exclude={"revision", "reason"}))
    instance, _, report, applied, violations = _prepare(session, version, edit)
    if violations:
        raise _has_conflicts(violations)
    after, _ = effect(instance, report, applied, edit.lesson_id)
    # The revision guard: the row is locked by this UPDATE; a concurrent edit that read
    # the same revision then finds it changed and writes nothing.
    revision = session.scalar(
        update(db.TimetableVersion)
        .where(
            db.TimetableVersion.id == version.id,
            db.TimetableVersion.revision == body.revision,
            db.TimetableVersion.status == db.VersionStatus.DRAFT,
        )
        .values(
            revision=db.TimetableVersion.revision + 1,
            instance_snapshot=applied.instance.model_dump(mode="json"),
            score=after.model_dump(mode="json"),
        )
        .returning(db.TimetableVersion.revision)
    )
    if revision is None:
        session.rollback()
        raise _stale(version)
    if edit.kind is not EditKind.TEACHER:
        row = session.get_one(
            db.VersionAssignment, (version.id, edit.lesson_id, edit.session_index)
        )
        moved = next(
            a
            for a in applied.assignments
            if (a.lesson_id, a.session_index) == (edit.lesson_id, edit.session_index)
        )
        row.day, row.start_period, row.room_id, row.week = (
            moved.day,
            moved.start_period,
            moved.room_id,
            moved.week,
        )
    parent = (
        session.get(db.TimetableVersion, version.parent_version_id)
        if version.parent_version_id
        else None
    )
    log = db.TimetableEdit(
        establishment_id=establishment.id,
        version_id=version.id,
        user_id=user.id,
        kind=edit.kind,
        lesson_id=edit.lesson_id,
        session_index=edit.session_index,
        before=applied.before,
        after=applied.after,
        after_publication=parent is not None and parent.status is not db.VersionStatus.DRAFT,
        revision=revision,
        score_before=score_summary(report),
        score_after=score_summary(after),
        reason=body.reason,
    )
    session.add(log)
    session.commit()
    session.refresh(version)
    return EditResult(version=_read(version), edit=_edit_read(log))


def _stale(version: db.TimetableVersion) -> ApiError:
    message = "the draft was changed meanwhile: reload it"
    return conflict(
        message,
        [ErrorItem(code="stale_revision", message=message, entity="version", id=str(version.id))],
    )


def _edit_read(log: db.TimetableEdit) -> EditRead:
    return EditRead.model_validate(
        {
            **{c: getattr(log, c) for c in EditRead.model_fields if c != "user"},
            "user": log.user.name if log.user else None,
        }
    )


@router.get(
    "/{version_id}/edits",
    summary="Manual edits of a version (oldest first)",
    description="The edits made on the version while it was a draft.",
)
def list_edits(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
) -> list[EditRead]:
    version = get_version(session, establishment, membership, version_id)
    rows = session.scalars(
        select(db.TimetableEdit)
        .where(db.TimetableEdit.version_id == version.id)
        .order_by(db.TimetableEdit.revision)
    )
    return [_edit_read(r) for r in rows]


# --- changes between two versions ------------------------------------------------------


@router.get(
    "/{version_id}/diff",
    summary="Changes from another version",
    description="Every session added, removed, moved (day, period, week), or given another "
    "room or teacher, from `against` to this version. `against`: a version id, or "
    "`published` (the default): the term's published version; for a published or "
    "archived version, the one published before it. `against_id` is null when there is nothing to "
    "compare with. `group_id` / `teacher_id` keep the changes of a group (its subgroups "
    "and its section's lessons included) or of a teacher (old or new).",
)
def diff_version(
    version_id: uuid.UUID,
    establishment: EstablishmentDep,
    membership: MembershipDep,
    session: SessionDep,
    against: str = "published",
    group_id: str | None = None,
    teacher_id: str | None = None,
) -> VersionDiff:
    version = get_version(session, establishment, membership, version_id)
    reference = _reference(session, establishment, membership, version, against)
    if reference is None:
        return VersionDiff(version_id=version.id, against_id=None, changes=[])
    changes = diff(
        Instance.model_validate(reference.instance_snapshot),
        assignments_of(session, reference.id),
        Instance.model_validate(version.instance_snapshot),
        assignments_of(session, version.id),
    )
    if group_id is not None:
        changes = for_group(changes, group_id)
    if teacher_id is not None:
        changes = for_teacher(changes, teacher_id)
    return VersionDiff(version_id=version.id, against_id=reference.id, changes=changes)


def _reference(
    session: Session,
    establishment: db.Establishment,
    membership: db.Membership,
    version: db.TimetableVersion,
    against: str,
) -> db.TimetableVersion | None:
    if against != "published":
        try:
            other = uuid.UUID(against)
        except ValueError as exc:
            raise ApiError(
                422,
                "invalid-data",
                "Invalid data",
                "against: a version id or 'published'",
                [
                    ErrorItem(
                        code="bad_against",
                        message="against: a version id or 'published'",
                        loc=["query", "against"],
                    )
                ],
            ) from exc
        return get_version(session, establishment, membership, other)
    if version.published_at is not None:  # published or archived: the publication before
        return session.scalar(
            select(db.TimetableVersion)
            .where(
                db.TimetableVersion.term_id == version.term_id,
                db.TimetableVersion.published_at < version.published_at,
            )
            .order_by(db.TimetableVersion.published_at.desc())
            .limit(1)
        )
    return session.scalar(
        select(db.TimetableVersion).where(
            db.TimetableVersion.term_id == version.term_id,
            db.TimetableVersion.status == db.VersionStatus.PUBLISHED,
        )
    )
