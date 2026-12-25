"""Public timetable pages: no account, the establishment's token in the path.

Only the published versions, through the whitelist of ``app.public.view``. An unknown or
revoked token, an unknown group or subgroup and an establishment without a published
version all get the same 404: nothing tells them apart. Responses carry an ETag and
``Cache-Control: private, no-cache`` (a 304 is cheap; a revoked link stops at once). Calls
are limited per IP, widely: a campus may share one IP (see docs/decisions.md).
"""

import hashlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Annotated

import redis
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.branding.models import PublicBranding
from app.colours import stored_colours
from app.config import get_settings
from app.db import models as db
from app.errors import PROBLEM_RESPONSES, ApiError, ErrorItem, Problem
from app.events import redis_client
from app.public import ics
from app.public import view as public
from app.public.calendar import TermCalendar, week_state
from app.routers.branding import logo_response, public_branding
from app.routers.deps import SessionDep
from app.routers.versions import assignments_of
from app.versions.diff import diff, for_audience, lessons_of
from solver.models import Instance
from solver.result import Assignment

log = logging.getLogger(__name__)

# Tunisia: UTC+1 all year (no daylight saving time since 2009).
TUNIS = timezone(timedelta(hours=1))


def get_public_redis() -> redis.Redis:
    return redis_client(get_settings().redis_url)


def public_today() -> date:
    return datetime.now(TUNIS).date()


def limit_per_ip(
    request: Request, client: Annotated[redis.Redis, Depends(get_public_redis)]
) -> None:
    """Fixed windows per IP. Redis unreachable: served anyway (fail-open)."""
    settings = get_settings()
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = int(now) // settings.public_window_s
    key = f"public:ip:{ip}:{window}"
    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, settings.public_window_s * 2)
        count = int(pipe.execute()[0])
    except redis.RedisError:
        log.warning("public rate limiter unreachable: request served")
        return
    if count > settings.public_requests_per_ip:
        retry = settings.public_window_s - int(now) % settings.public_window_s
        message = "too many requests; try again in a moment"
        raise ApiError(
            429,
            "too-many-requests",
            "Too many requests",
            message,
            [ErrorItem(code="too_many_requests", message=message)],
            headers={"Retry-After": str(retry)},
        )


router = APIRouter(
    prefix="/public/{token}",
    tags=["public"],
    dependencies=[Depends(limit_per_ip)],
    responses={
        **PROBLEM_RESPONSES,
        429: {"model": Problem, "description": "Too many requests from this IP"},
    },
)

TodayDep = Annotated[date, Depends(public_today)]


def _gone() -> ApiError:
    """The one answer for whatever does not exist (no oracle)."""
    return ApiError(404, "not-found", "Not found", "no such page")


@dataclass(frozen=True)
class _Published:
    version: db.TimetableVersion
    term: db.Term

    @property
    def instance(self) -> Instance:
        return Instance.model_validate(self.version.instance_snapshot)


def published_versions(session: Session, establishment_id: object) -> list[_Published]:
    rows = session.execute(
        select(db.TimetableVersion, db.Term)
        .join(db.Term, db.Term.id == db.TimetableVersion.term_id)
        .where(
            db.TimetableVersion.establishment_id == establishment_id,
            db.TimetableVersion.status == db.VersionStatus.PUBLISHED,
        )
    ).all()
    return [_Published(v, t) for v, t in rows]


def current_published(published: list[_Published], today: date) -> _Published:
    """The term holding today, else the latest one (by start, then publication)."""

    def holds(p: _Published) -> bool:
        t = p.term
        return (
            t.starts_on is not None and t.ends_on is not None and t.starts_on <= today <= t.ends_on
        )

    def recency(p: _Published) -> tuple[bool, date, datetime]:
        assert p.version.published_at is not None
        return (holds(p), p.term.starts_on or date.min, p.version.published_at)

    return max(published, key=recency)


@dataclass(frozen=True)
class _Site:
    establishment: db.Establishment
    published: list[_Published]


def get_site(token: str, session: SessionDep) -> _Site:
    link = session.scalar(select(db.PublicLink).where(db.PublicLink.token == token))
    if link is None:
        raise _gone()
    establishment = session.get(db.Establishment, link.establishment_id)
    published = published_versions(session, link.establishment_id)
    if establishment is None or not published:
        raise _gone()
    return _Site(establishment, published)


SiteDep = Annotated[_Site, Depends(get_site)]


def _etag(*parts: object) -> str:
    return '"' + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:32] + '"'


def _cached(request: Request, etag: str, build: Callable[[], Response]) -> Response:
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    match = request.headers.get("if-none-match", "")
    if etag in {t.strip().removeprefix("W/") for t in match.split(",")}:
        return Response(status_code=304, headers=headers)
    response = build()
    response.headers.update(headers)
    return response


def _json(model: BaseModel) -> Response:
    return Response(model.model_dump_json(), media_type="application/json")


def _term(term: db.Term) -> public.PublicTerm:
    return public.PublicTerm(
        label=term.label,
        starts_on=term.starts_on,
        ends_on=term.ends_on,
        holiday_weeks=list(term.holiday_weeks),
    )


def _calendar(term: db.Term) -> TermCalendar | None:
    if term.starts_on is None or term.ends_on is None:
        return None
    return TermCalendar(term.starts_on, term.ends_on, frozenset(term.holiday_weeks))


def _versions_key(site: _Site) -> list[str]:
    return sorted(f"{p.version.id}:{p.version.published_at}" for p in site.published)


@router.get(
    "",
    summary="The establishment's public page: its term and groups",
    response_model=public.PublicIndex,
)
def public_index(
    token: str, site: SiteDep, request: Request, today: TodayDep, session: SessionDep
) -> Response:
    current = current_published(site.published, today)
    brand = public_branding(session, site.establishment.id)
    return _cached(
        request,
        _etag("index", token, site.establishment.name, _versions_key(site), today, brand),
        lambda: _json(
            public.PublicIndex(
                establishment=site.establishment.name,
                term=_term(current.term),
                groups=public.groups(current.instance),
                branding=brand,
            )
        ),
    )


@router.get(
    "/branding",
    summary="The establishment's charter on the public pages (day theme, fonts, logo)",
    description="Read by the server that renders the page, so that the first HTML already "
    "carries the colours.",
    response_model=PublicBranding,
)
def public_branding_of(
    token: str, site: SiteDep, request: Request, session: SessionDep
) -> Response:
    brand = public_branding(session, site.establishment.id)
    return _cached(request, _etag("branding", token, brand), lambda: _json(brand))


@router.get(
    "/logo",
    summary="The establishment's logo (PNG; 404 when there is none)",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def public_logo(site: SiteDep, request: Request, session: SessionDep) -> Response:
    logo = session.get(db.EstablishmentLogo, site.establishment.id)
    if logo is None:
        raise _gone()
    return logo_response(request, logo)


def _previous(session: Session, version: db.TimetableVersion) -> db.TimetableVersion | None:
    return session.scalar(
        select(db.TimetableVersion)
        .where(
            db.TimetableVersion.term_id == version.term_id,
            db.TimetableVersion.published_at < version.published_at,
        )
        .order_by(db.TimetableVersion.published_at.desc())
        .limit(1)
    )


@router.get(
    "/groups/{group_id}",
    summary="The published timetable of a group (or of one of its subgroups)",
    description="Its sessions, where today falls in the term (week A or B, holidays) and "
    "what changed for it at the last publication.",
    response_model=public.PublicTimetable,
)
def public_group(
    token: str,
    group_id: str,
    site: SiteDep,
    session: SessionDep,
    request: Request,
    today: TodayDep,
    subgroup: str | None = None,
) -> Response:
    current = current_published(site.published, today)
    instance = current.instance
    found = public.find(instance, group_id, subgroup)
    if found is None:
        raise _gone()
    group, chosen = found
    version, term = current.version, current.term
    assert version.published_at is not None
    etag = _etag(
        "group", token, site.establishment.name, _versions_key(site), group_id, subgroup, today
    )

    def build() -> Response:
        colours = stored_colours(session, site.establishment.id)
        calendar = _calendar(term)
        previous = _previous(session, version)
        changes = None
        if previous is not None:
            old = Instance.model_validate(previous.instance_snapshot)
            items = for_audience(
                diff(
                    old,
                    assignments_of(session, previous.id),
                    instance,
                    _assignments(session, version),
                ),
                old,
                instance,
                group_id,
                subgroup,
            )
            changes = public.PublicChanges(
                published_at=version.published_at or datetime.now(UTC),
                items=public.changes(old, instance, items),
            )
        return _json(
            public.PublicTimetable(
                establishment=site.establishment.name,
                term=_term(term),
                published_at=version.published_at or datetime.now(UTC),
                group=group,
                subgroup=chosen,
                days=list(instance.grid.days),
                periods=[
                    public.PublicPeriod(start=p.start, end=p.end) for p in instance.grid.periods
                ],
                sessions=public.sessions(
                    instance, _assignments(session, version), group_id, subgroup, colours
                ),
                week=None if calendar is None else public.week(week_state(calendar, today), today),
                changes=changes,
                calendar=calendar is not None,
            )
        )

    return _cached(request, etag, build)


def _assignments(session: Session, version: db.TimetableVersion) -> list[Assignment]:
    return assignments_of(session, version.id)


@router.get(
    "/groups/{group_id}/calendar.ics",
    summary="Calendar subscription of a group (or of one of its subgroups)",
    description="Every dated session of the published terms that have a start and an end "
    "(holiday weeks skipped, A/B counted on teaching weeks). Updated at each publication.",
    response_class=Response,
    responses={200: {"content": {"text/calendar": {}}}},
)
def public_calendar(
    token: str,
    group_id: str,
    site: SiteDep,
    session: SessionDep,
    request: Request,
    today: TodayDep,
    subgroup: str | None = None,
) -> Response:
    current = current_published(site.published, today)
    found = public.find(current.instance, group_id, subgroup)
    if found is None:
        raise _gone()
    group, chosen = found
    dated = [(p, c) for p in site.published if (c := _calendar(p.term)) is not None]
    if not dated:
        raise _gone()
    etag = _etag("ics", token, site.establishment.name, _versions_key(site), group_id, subgroup)

    def build() -> Response:
        events: list[ics.Event] = []
        for p, calendar in sorted(dated, key=lambda x: x[1].starts_on):
            instance = p.instance
            events += ics.term_events(
                str(p.term.id),
                calendar,
                instance,
                _assignments(session, p.version),
                lessons_of(instance, group_id, subgroup),
                sequence=p.version.number,
            )
        name = " · ".join(
            x for x in (site.establishment.name, group.name, chosen.name if chosen else None) if x
        )
        stamp = max(p.version.published_at or datetime.now(UTC) for p, _ in dated)
        filename = f"{group.id}{'-' + chosen.id if chosen else ''}.ics"
        return Response(
            ics.feed(name, events, stamp),
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    return _cached(request, etag, build)
