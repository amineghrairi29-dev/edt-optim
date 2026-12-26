"""API schemas.

Create and Read schemas of the business entities are the solver models themselves
(``solver.models.Teacher`` ...): one source of truth, rules not duplicated. Update
schemas are partial versions built from the same field types; the merged entity is
validated again by the solver model. Cross-entity rules stay on ``Instance``.
"""

import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.auth.passwords import MAX_LENGTH as PASSWORD_MAX_LENGTH
from app.branding.colors import normalise
from app.branding.fonts import DEFAULT_HEADING, DEFAULT_TEXT, FontKey
from app.branding.models import LogoInfo, ThemeTokens
from app.branding.palette import ColorRole, Theme
from app.branding.presets import PresetKey
from app.db.models import (
    EMAIL_LENGTH,
    JobStatus,
    NlpTarget,
    Role,
    RunKind,
    TokenKind,
    VersionStatus,
)
from app.errors import ErrorItem
from app.export.tiles import TileName
from app.versions.diff import Change
from app.versions.edits import Edit, EditKind, Effect
from nlp.models import Question as NlpQuestion
from solver.diagnosis import CauseCode
from solver.metrics import Verdict
from solver.models import (
    Day,
    Hours,
    Id,
    Name,
    RoomKind,
    Semester,
    SessionKind,
    SubjectRoomKinds,
    TimeSlot,
)
from solver.result import ModelStats, ScoreReport, SolveMode, SolveReason, SolveStatus
from solver.scenario import MAX_CHANGES, ChangeIssueCode
from solver.scenario import Change as ScenarioChange


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Update(_Strict):
    """PATCH body: absent fields are kept; ``null`` is refused, except for the fields of
    ``nullable`` where it clears the value."""

    nullable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _no_null(self) -> Self:
        nulls = sorted(
            f for f in self.model_fields_set if getattr(self, f) is None and f not in self.nullable
        )
        if nulls:
            raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return self

    def changes(self) -> dict[str, object]:
        return self.model_dump(mode="json", exclude_unset=True)


class SubjectColourUpdate(_Strict):
    colour: TileName = Field(examples=["saffron"])


class SubjectColour(BaseModel):
    subject_id: str
    colour: TileName


class EstablishmentCreate(_Strict):
    name: Name = Field(examples=["Centre de formation Les Berges"])


class EstablishmentUpdate(_Update):
    name: Name | None = None


class EstablishmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
    role: Role = Field(description="Role of the signed-in user in this establishment")


# --- accounts, sessions, members ---------------------------------------------------------

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=EMAIL_LENGTH,
        pattern=r"^[^@\s]+@[^@\s]+$",
    ),
    Field(examples=["admin@centre.tn"]),
]
# Checked against the policy by the route (error codes); only bounded here.
Password = Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]
LinkTokenValue = Annotated[str, Field(min_length=1, max_length=128)]


class LoginRequest(_Strict):
    email: Email
    password: Password


class MembershipRead(BaseModel):
    establishment_id: uuid.UUID
    establishment_name: str
    role: Role


class Me(BaseModel):
    """The signed-in user."""

    id: uuid.UUID
    email: str
    name: str
    is_superadmin: bool
    memberships: list[MembershipRead]


class PasswordChange(_Strict):
    current_password: Password
    new_password: Password


class SignupRequest(_Strict):
    email: Email
    name: Name
    password: Password


class LinkToken(_Strict):
    token: LinkTokenValue


class LinkInfo(BaseModel):
    """What a single-use link does, shown before it is used."""

    kind: TokenKind
    establishment_name: str
    email: str
    role: Role | None = None
    account_exists: bool = Field(description="An account already uses this email")
    signed_in_email: str | None = Field(description="Email of the current session, if any")


class LinkAccept(_Strict):
    token: LinkTokenValue
    name: Name | None = Field(default=None, description="New account: required")
    password: Password | None = Field(
        default=None, description="New account or password reset: required"
    )


class MemberRead(BaseModel):
    user_id: uuid.UUID
    email: str
    name: str
    role: Role
    since: datetime


class MemberUpdate(_Strict):
    role: Role


class InvitationCreate(_Strict):
    email: Email
    role: Role = Role.READER


class InvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Role
    created_at: datetime
    expires_at: datetime


class LinkCreated(BaseModel):
    """A new single-use link. The token is shown this once: only its hash is stored."""

    id: uuid.UUID
    kind: TokenKind
    email: str
    token: str
    expires_at: datetime


class TeacherUpdate(_Update):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"avoid": [{"day": "WED", "period": 3}]}]}
    )

    name: Name | None = None
    unavailable: frozenset[TimeSlot] | None = None
    avoid: frozenset[TimeSlot] | None = None


class RoomUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"capacity": 28}]})

    name: Name | None = None
    capacity: PositiveInt | None = None
    kind: RoomKind | None = None
    unavailable: frozenset[TimeSlot] | None = None


class SectionUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "L1 Gestion"}]})

    name: Name | None = None
    unavailable: frozenset[TimeSlot] | None = None


class GroupUpdate(_Update):
    """``size: null`` removes the group's own size (a group split into subgroups)."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"size": 24}]})
    nullable = frozenset({"size"})

    name: Name | None = None
    section_id: Id | None = None
    size: PositiveInt | None = None
    unavailable: frozenset[TimeSlot] | None = None


class SubgroupUpdate(_Update):
    model_config = ConfigDict(json_schema_extra={"examples": [{"size": 12}]})

    name: Name | None = None
    group_id: Id | None = None
    size: PositiveInt | None = None
    unavailable: frozenset[TimeSlot] | None = None


class SubjectUpdate(_Update):
    """``room_kind: null``: the establishment's default room kind of each session kind."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"room_kind": "lab_info"}]})
    nullable = frozenset({"room_kind"})

    name: Name | None = None
    room_kind: RoomKind | None = None
    room_kinds: SubjectRoomKinds | None = None


_AUDIENCE = ("section_id", "group_id", "subgroup_id")
_RHYTHM = ("sessions_per_week", "fortnightly_sessions")


class LessonUpdate(_Update):
    """Giving one of ``section_id``, ``group_id`` and ``subgroup_id`` replaces the
    audience (the other two are cleared). ``room_kind: null`` removes the override.

    The rhythm is given either in sessions (``sessions_per_week``, ``fortnightly_sessions``)
    or as a semester volume (``volume_h``): giving one replaces the other.
    ``volume_h: null`` goes back to sessions (give them in the same request)."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"sessions_per_week": 3}]})
    nullable = frozenset({"room_kind", "volume_h"})

    section_id: Id | None = None
    group_id: Id | None = None
    subgroup_id: Id | None = None
    subject_id: Id | None = None
    teacher_id: Id | None = None
    sessions_per_week: NonNegativeInt | None = None
    fortnightly_sessions: NonNegativeInt | None = None
    volume_h: Hours | None = None
    duration: PositiveInt | None = None
    kind: SessionKind | None = None
    room_kind: RoomKind | None = None

    def changes(self) -> dict[str, object]:
        changes = super().changes()
        if any(key in changes for key in _AUDIENCE):
            changes = {key: None for key in _AUDIENCE} | changes
        if changes.get("volume_h") is not None:
            changes = {"sessions_per_week": 0, "fortnightly_sessions": 0} | changes
        elif any(key in changes for key in _RHYTHM):
            changes = {"volume_h": None} | changes
        return changes


class SemesterSettings(Semester):
    """The semester (its weeks, period length and rhythm table) and its first day.

    ``start`` tells which real week is week A: the week holding it, then every other week.
    Null while unknown (the timetable then shows weeks A and B without dates)."""

    start: date | None = Field(default=None, examples=["2027-02-01"])


class ValidationReport(BaseModel):
    """Result of a validation: invalid data is a normal answer, not an HTTP error."""

    valid: bool
    errors: list[ErrorItem] = Field(default_factory=list)


class ImportSummary(BaseModel):
    replaced: bool  # true if existing data was replaced
    teachers: int
    rooms: int
    sections: int
    groups: int
    subgroups: int
    subjects: int
    lessons: int
    converted_groups: list[str] = Field(
        default_factory=list,
        description="Groups of a document written before sections, each given its own "
        "section (same id and name)",
    )


# --- solves ----------------------------------------------------------------------------


class SolveRequest(_Strict):
    time_limit_s: int = Field(default=60, ge=1, le=600, description="Search time limit")
    seed: NonNegativeInt = Field(default=0, description="Random seed of the search")
    mode: SolveMode = Field(default=SolveMode.AUTO, description="auto, two_phase or direct")


class SolveDurations(BaseModel):
    """Durations the "Générer" screen offers, chosen by the instance's size."""

    sessions: int = Field(description="Sessions a week of the current data")
    large: bool = Field(description="At least the configured number of sessions")
    durations: list[int] = Field(examples=[[60, 300, 600]], description="Seconds, ascending")
    default: int = Field(examples=[300])


class SolveParams(BaseModel):
    time_limit_s: int
    seed: int
    num_workers: int  # CP-SAT threads used by the worker


class SolveRunSummary(BaseModel):
    """A solve run. ``job_status`` is the job's life cycle; ``status`` the solver's answer
    (a succeeded job can say INFEASIBLE)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: RunKind = Field(
        default=RunKind.REGULAR,
        description="regular: the establishment's data; scenario: a what-if scenario; "
        "control: a scenario's base without its changes, solved with the same duration",
    )
    scenario_id: uuid.UUID | None = None
    job_status: JobStatus
    requested_mode: SolveMode
    params: SolveParams
    mode: SolveMode | None = None
    fallback_used: bool | None = None
    status: SolveStatus | None = None
    reason: SolveReason | None = None
    objective_value: int | None = None
    best_bound: int | None = None
    gap_pct: float | None = None
    weeks: int = Field(
        default=1,
        description="Weeks of the cycle: 2 when a lesson has fortnightly sessions (week A "
        "and week B). The objective and the bound cover every week; the score shown is "
        "per week (objective / weeks).",
    )
    error: str | None = None
    started_by: str | None = Field(
        default=None, description="Name of who started it (null if unknown or deleted)"
    )
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class CauseRead(BaseModel):
    """A reason why no timetable exists (solver.diagnosis). ``needed`` and ``available`` are
    periods per week (sessions for a lesson); ``changes`` are positions in a scenario's
    list of changes: removing any one is enough, or all of them if ``together``."""

    code: CauseCode
    entity: str
    id: str
    needed: float = 0
    available: float = 0
    changes: list[int] = Field(default_factory=list)
    together: bool = False


class Diagnosis(BaseModel):
    proved: bool = Field(description="The solver proved it impossible (else: time ran out)")
    causes: list[CauseRead] = Field(description="At most three, the surest first")


class SolveRunRead(SolveRunSummary):
    stats: ModelStats | None = None
    score: ScoreReport | None = None
    diagnosis: Diagnosis | None = None


# --- terms and timetable versions ---------------------------------------------------------

Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(examples=["2025-2026 S1"]),
]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


def _mondays(days: list[date] | None) -> list[date] | None:
    """Any day of each holiday week, kept as its Monday, once, in order."""
    if days is None:
        return None
    return sorted({d - timedelta(days=d.weekday()) for d in days})


HolidayWeeks = Annotated[
    list[date],
    AfterValidator(_mondays),
    Field(
        max_length=52,
        description="Weeks without classes (any day of each; kept as its Monday). They do "
        "not count in the A/B cycle.",
    ),
]


class TermCreate(_Strict):
    label: Label
    starts_on: date | None = None
    ends_on: date | None = None
    holiday_weeks: HolidayWeeks = []


class TermUpdate(_Update):
    nullable: ClassVar[frozenset[str]] = frozenset({"starts_on", "ends_on"})

    label: Label | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    holiday_weeks: HolidayWeeks | None = None


class TermRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    starts_on: date | None
    ends_on: date | None
    holiday_weeks: list[date]
    created_at: datetime


class PublicLinkRead(BaseModel):
    token: str
    url: str = Field(description="The public page of the establishment.")
    created_at: datetime


class QrCodesRequest(_Strict):
    group_ids: list[str] | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Groups to print, in this order; null: every group",
    )


class VersionCreate(_Strict):
    """A draft from a finished solve (``run_id``) or a copy of a version
    (``from_version_id``: "revise"; its term by default)."""

    term_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    from_version_id: uuid.UUID | None = None
    note: Note | None = None

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.run_id is None) == (self.from_version_id is None):
            raise ValueError("give either run_id or from_version_id")
        if self.run_id is not None and self.term_id is None:
            raise ValueError("a draft from a solve needs its term_id")
        return self


class VersionSummary(BaseModel):
    id: uuid.UUID
    term_id: uuid.UUID
    number: int
    status: VersionStatus
    revision: int = Field(description="Edits of the draft so far: send it with the next edit")
    source_run_id: uuid.UUID | None
    parent_version_id: uuid.UUID | None
    note: str | None
    created_by: str | None = Field(description="Name of its author (null if deleted)")
    created_at: datetime
    published_by: str | None
    published_at: datetime | None
    score_total: int = Field(description="Score of the whole cycle (per week: / weeks)")
    weeks: int
    from_scenario: bool = Field(
        default=False, description="Made from a scenario's solve: depends on its changes"
    )


class VersionRead(VersionSummary):
    score: ScoreReport
    scenario_changes: list[ScenarioChange] = Field(
        default_factory=list,
        description="The scenario changes this version depends on (empty if not from a "
        "scenario); a 409 scenario_changes_pending names them by index",
    )


class PublishRequest(_Strict):
    expected_published_id: uuid.UUID | None = Field(
        description="The term's published version as the user saw it (null: none). If "
        "another one was published since, 409 `published_changed`."
    )
    confirm_scenario_changes: bool = Field(
        default=False,
        description="A version made from a scenario depends on its changes: those not "
        "true of the establishment's data are refused (409 `scenario_changes_pending`, one "
        "item per change) unless confirmed here.",
    )


class EditRequest(Edit):
    revision: NonNegativeInt = Field(description="The draft's revision as read")
    reason: Note | None = None


class EditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_id: uuid.UUID | None
    kind: EditKind
    lesson_id: str
    session_index: int
    before: dict[str, Any]
    after: dict[str, Any]
    after_publication: bool
    revision: int
    score_before: dict[str, Any]
    score_after: dict[str, Any]
    reason: str | None
    user: str | None = None
    created_at: datetime


class EditPreview(BaseModel):
    """What an edit would do: refused (``violations``) or its effect on the score."""

    allowed: bool
    violations: list[ErrorItem]
    effect: Effect | None


class EditResult(BaseModel):
    version: VersionRead
    edit: EditRead


class VersionDiff(BaseModel):
    version_id: uuid.UUID
    against_id: uuid.UUID | None = Field(
        description="The version compared with (null: none to compare with)"
    )
    changes: list[Change]


# --- what-if scenarios (phase D, item 1) -------------------------------------------------

ScenarioName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(examples=["Sans la salle B12"]),
]
ScenarioChanges = Annotated[list[ScenarioChange], Field(max_length=MAX_CHANGES)]


class ScenarioCreate(_Strict):
    name: ScenarioName
    base_version_id: uuid.UUID | None = Field(
        default=None,
        description="The version whose data is copied (frozen); null: the term's published version",
    )
    changes: ScenarioChanges = []


class ScenarioUpdate(_Strict):
    """PATCH body: absent fields are kept (``null`` is refused)."""

    name: ScenarioName | None = None
    changes: ScenarioChanges | None = None

    @model_validator(mode="after")
    def _no_null(self) -> Self:
        if nulls := sorted(f for f in self.model_fields_set if getattr(self, f) is None):
            raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return self


class ChangeIssueRead(BaseModel):
    index: int = Field(description="Position of the change in the list")
    code: ChangeIssueCode
    message: str


class ScenarioSummary(BaseModel):
    id: uuid.UUID
    term_id: uuid.UUID
    name: str
    base_version_id: uuid.UUID | None = Field(description="Null if that version was deleted")
    base_version_number: int
    change_count: int
    created_by: str | None
    created_at: datetime
    updated_at: datetime
    latest_run: SolveRunSummary | None = Field(description="Its last solve, if any")
    stale: bool = Field(
        description="The changes were edited after the last solve: its result is obsolete"
    )


class ScenarioRead(ScenarioSummary):
    changes: list[ScenarioChange]
    issues: list[ChangeIssueRead] = Field(
        description="Changes that cannot apply to the base (skipped)"
    )
    errors: list[ErrorItem] = Field(
        description="Why the base with its changes is not a valid instance (empty: valid)"
    )


class ScenarioSolves(BaseModel):
    scenario: SolveRunRead
    control: SolveRunRead
    control_reused: bool = Field(
        description="The control was already solved (or queued) for this base and duration"
    )


class IndicatorDelta(BaseModel):
    indicator: str
    control: float
    scenario: float
    relative: float = Field(description="(scenario - control) / max(|control|, 1)")
    verdict: Verdict = Field(
        description="not_significant below the noise threshold; neutral: no better side"
    )
    published: float | None = Field(
        description="The term's published version, for information (not compared)"
    )


class ScenarioComparison(BaseModel):
    scenario_run_id: uuid.UUID | None
    control_run_id: uuid.UUID | None
    ready: bool = Field(description="Both solves finished with a timetable")
    feasible: bool | None = Field(
        description="The scenario has a timetable (null: not finished or never solved)"
    )
    stale: bool
    threshold: float = Field(description="Relative difference under which it is noise")
    deltas: list[IndicatorDelta]
    published_version_id: uuid.UUID | None
    published_version_number: int | None
    diagnosis: Diagnosis | None = Field(description="Why the scenario has no timetable")


class IndicatorValue(BaseModel):
    indicator: str
    value: float


class SlotUseRead(BaseModel):
    """Rooms used in a slot of the grid (mean of the weeks) against the rooms open then."""

    day: Day
    period: int
    used: float
    open: int


class TeacherLoadRead(BaseModel):
    """A teacher's week (mean of the weeks): periods taught, days of presence, gaps."""

    teacher_id: str
    name: str
    periods: float
    days: float
    gaps: float


class DashboardScenario(BaseModel):
    id: uuid.UUID
    name: str
    change_count: int
    stale: bool
    feasible: bool | None
    ready: bool
    better: int = Field(description="Indicators better than the control")
    worse: int = Field(description="Indicators worse than the control")


class Dashboard(BaseModel):
    """A term at a glance: its published version and its scenarios."""

    term_id: uuid.UUID
    version: VersionSummary | None = Field(description="The published version (null: none)")
    indicators: list[IndicatorValue]
    room_use: list[SlotUseRead]
    teacher_loads: list[TeacherLoadRead]
    scenarios: list[DashboardScenario]


# --- charter (phase C, item 4) ---------------------------------------------------------


def _hex(value: object) -> str:
    try:
        return normalise(str(value))
    except ValueError:
        raise PydanticCustomError("invalid_color", "a colour is written #RRGGBB") from None


def _font(value: object) -> object:
    if value not in {k.value for k in FontKey}:
        raise PydanticCustomError("unknown_font", "this font is not in the catalogue")
    return value


HexColor = Annotated[str, BeforeValidator(_hex), Field(examples=["#0069B4"])]
FontChoice = Annotated[FontKey, BeforeValidator(_font)]


class BrandingInput(_Strict):
    """The charter as typed: three colours (any, fixed for contrast when served), two fonts."""

    primary: HexColor = Field(description="Actions: buttons, focus ring")
    secondary: HexColor = Field(description="Selection: tabs, segments, active item, links")
    accent: HexColor = Field(description="Highlights: score, status badges, what changed")
    font_heading: FontChoice = DEFAULT_HEADING
    font_text: FontChoice = DEFAULT_TEXT
    preset: PresetKey | None = Field(default=None, description="The preset it started from")


class BrandingAdjustment(BaseModel):
    role: ColorRole
    theme: Theme
    requested: str
    applied: str = Field(description="Same hue, lightness moved until AA on the theme")
    ratio: float = Field(description="Worst contrast of the applied colour on the theme")


class BrandingPalette(BaseModel):
    night: ThemeTokens
    day: ThemeTokens
    print: ThemeTokens
    adjustments: list[BrandingAdjustment]


class BrandingRead(BaseModel):
    custom: bool = Field(description="false: no charter, the Zellige defaults")
    primary: str | None = Field(description="As typed; null without a charter")
    secondary: str | None
    accent: str | None
    font_heading: FontKey
    font_text: FontKey
    preset: PresetKey | None
    palette: BrandingPalette
    logo: LogoInfo | None
    updated_at: datetime | None


class FontPairRead(BaseModel):
    key: FontKey
    label: str
    latin: str
    arabic: str


class PresetRead(BaseModel):
    key: PresetKey
    label: str
    primary: str
    secondary: str
    accent: str
    font_heading: FontKey
    font_text: FontKey


class BrandingCatalogue(BaseModel):
    fonts: list[FontPairRead]
    presets: list[PresetRead]


# --- natural-language constraints (phase D, item 2) --------------------------------------

NlpSentence = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    Field(examples=["Karim Haddouri absent lundi matin"]),
]
NlpDecision = Literal["accepted", "corrected", "refused"]
NlpError = Literal[
    "no_model", "no_worker", "no_data", "unreachable", "rate_limited", "refused", "bad_response"
]


class NlpInterpretCreate(_Strict):
    sentence: NlpSentence
    target: NlpTarget = Field(
        description="scenario: any change of a scenario; unavailability: the teachers' page "
        "(unavailable or would rather not)"
    )
    term_id: uuid.UUID | None = Field(default=None, description="With a scenario")
    scenario_id: uuid.UUID | None = Field(
        default=None, description="The scenario the sentence is about (its changes so far count)"
    )

    @model_validator(mode="after")
    def _context(self) -> Self:
        with_scenario = self.term_id is not None and self.scenario_id is not None
        if self.target is NlpTarget.SCENARIO and not with_scenario:
            raise ValueError("a scenario sentence needs term_id and scenario_id")
        if self.target is NlpTarget.UNAVAILABILITY and (self.term_id or self.scenario_id):
            raise ValueError("a teachers' page sentence takes no term_id nor scenario_id")
        return self


class NlpResult(BaseModel):
    changes: list[ScenarioChange] = Field(description="To confirm one by one; nothing applied")
    questions: list[NlpQuestion] = Field(
        description="What to ask the admin (an unknown or ambiguous name, a day outside the "
        "grid, a request no change expresses...)"
    )


class NlpInterpretationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    target: NlpTarget
    status: JobStatus = Field(description="succeeded or failed at once (rules), else queued")
    sentence: str
    sent: str | None = Field(
        description="What a model received: aliases for names, masked words online"
    )
    provider: str | None = Field(description="rules, ollama, groq")
    model: str | None
    result: NlpResult | None
    error: NlpError | None
    decisions: list[NlpDecision] | None
    created_at: datetime
    finished_at: datetime | None


class NlpDecisions(_Strict):
    decisions: list[NlpDecision] = Field(
        max_length=MAX_CHANGES, description="One per change of the result, in order"
    )


class NlpSettings(BaseModel):
    online_allowed: bool = Field(description="An online model (Groq) may read the sentences")
    local_model: str | None = Field(description="The local model (Ollama), if one is set up")
    online_model: str | None = Field(description="The online model, if a key is set up")


class NlpSettingsUpdate(_Strict):
    online_allowed: bool
