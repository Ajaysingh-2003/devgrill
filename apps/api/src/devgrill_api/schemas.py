"""Wire models for /v1 (snake_case JSON; the generated TS client maps to camelCase)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from importlib.resources import files
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StrictBool,
    StringConstraints,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

from devgrill.domain.enums import (
    Access,
    ApproachOutcome,
    AttemptMode,
    AttemptState,
    ChallengeKind,
    Difficulty,
    ExperienceLevel,
    QuickfireKind,
    Role,
    ScenarioStatus,
    StreakMode,
)
from devgrill.domain.spec import BriefingSpec, ServiceKind

ScenarioProgress = Literal["solved", "attempted", "new"]

#: IANA zones (from the pinned tzdata package) as one named enum, so the contract and the
#: generated client share a single `Timezone` type listing exactly the accepted values.
if TYPE_CHECKING:
    Timezone = str  # the members are only known at runtime
else:
    # From the pinned tzdata package, not available_timezones(): on Linux that also lists the
    # system zoneinfo (e.g. "localtime"), so the contract would differ between machines.
    _ZONES = files("tzdata").joinpath("zones").read_text(encoding="utf-8").split()
    Timezone = StrEnum("Timezone", {zone: zone for zone in sorted(_ZONES)})
DEFAULT_TIMEZONE = Timezone("Asia/Kolkata")


class Model(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Input(BaseModel):
    """Request bodies: unknown fields are rejected; booleans are StrictBool (no 0 -> False)."""

    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------------- catalog


class TrackProgress(Model):
    solved: int
    attempted: int
    mastery_pct: int = Field(ge=0, le=100)
    rating: float | None


class TrackSummary(Model):
    slug: str
    title: str
    summary: str
    icon: ServiceKind
    position: int
    scenario_count: int
    topics: list[str]
    progress: TrackProgress | None = Field(default=None, description="Only for signed-in callers.")


class ScenarioCard(Model):
    slug: str
    title: str
    summary: str
    difficulty: Difficulty
    est_minutes: int
    tags: list[str]
    track_slug: str
    topic_slug: str | None
    topic_title: str | None
    #: Which plans can play it live (ADR 013).
    access: Access = Access.PRO
    #: False for drills that aren't playable yet (a briefing only).
    playable: bool = True
    progress: ScenarioProgress | None = Field(
        default=None, description="Only for signed-in callers."
    )


class TopicOut(Model):
    slug: str
    title: str
    has_primer: bool
    #: A four-minute read on the topic (Markdown: headings, lists, code blocks; no HTML).
    primer_md: str | None = None
    scenarios: list[ScenarioCard]


class TrackDetail(TrackSummary):
    topics_detail: list[TopicOut]


class ScenarioPage(Model):
    items: list[ScenarioCard]
    next_cursor: str | None


class ScenarioStats(Model):
    players: int
    solve_rate_pct: int | None = Field(description="Null until enough attempts have ended.")
    median_minutes: int | None


class RealOutageIntroOut(Model):
    """A real outage as shown before play (9D, ADR 027): who, when, and what users saw. Never
    the cause."""

    #: The company, or a neutral name when the outage has been anonymized.
    name: str
    occurred_on: date
    symptom: str
    disclaimer: str


class RealOutageSourceOut(Model):
    title: str
    url: str


class RealOutageRevealOut(RealOutageIntroOut):
    """What really happened, on the debrief once the run is over."""

    retelling: str
    timeline: list[str]
    they_changed: str
    #: The company's own write-up (empty when anonymized).
    sources: list[RealOutageSourceOut]


class OutagePageOut(RealOutageIntroOut):
    """The real outage due for this player today, for the modal."""

    slug: str
    track_slug: str
    #: The player's plan includes it (Pro). Free players get `upgrade` instead.
    playable: bool
    upgrade: bool


class OutagePageResult(Model):
    #: None when nothing is due today.
    outage: OutagePageOut | None


class RealOutageSolvedOut(Model):
    """A real outage the player fixed, for their profile's collection."""

    slug: str
    track_slug: str
    name: str
    occurred_on: date
    resolved_at: datetime
    minutes: float
    hints: int


class Briefing(ScenarioCard):
    version: int
    track_title: str
    briefing: BriefingSpec
    stats: ScenarioStats
    modes: list[AttemptMode]
    warmup: ScenarioCard | None = Field(
        default=None, description="An easier scenario from the same track, if any."
    )
    #: Set for a real outage (9D): the company, date and symptom it was rebuilt from.
    real_outage: RealOutageIntroOut | None = None


class ApproachOut(Model):
    key: str
    name: str
    outcome: ApproachOutcome
    idea_md: str
    pros: list[str]
    cons: list[str]


class ChallengeOut(Model):
    kind: ChallengeKind
    starts_at: datetime
    ends_at: datetime
    scenario: ScenarioCard
    players: int


# ------------------------------------------------------------------------ profile


#: What the player does day to day (onboarding); it only shapes suggestions.
JobRole = Literal["backend", "sre", "frontend", "data", "student", "other"]
#: Local hours the daily email can go out at (devgrill.domain.digest.SEND_HOURS).
DigestHour = Literal[8, 9, 13, 18, 21]


class Prefs(Model):
    theme: Literal["system", "light", "dark"] = "system"
    motion: Literal["system", "reduce", "full"] = "system"
    sounds: bool = False
    pro_mode: bool = False
    streak_mode: StreakMode = StreakMode.DAILY
    #: IANA zone used for streak days; India-first default.
    timezone: Timezone = DEFAULT_TIMEZONE
    job_role: JobRole | None = None
    #: Onboarding was finished or skipped: sign-in stops offering it.
    onboarded: bool = False
    #: The daily email (opt-in): today's drill and your streak, at most once a day.
    email_digest: bool = False
    digest_hour: DigestHour = 9


class PrefsPatch(Input):
    theme: Literal["system", "light", "dark"] | None = None
    motion: Literal["system", "reduce", "full"] | None = None
    sounds: StrictBool | None = None
    pro_mode: StrictBool | None = None
    streak_mode: StreakMode | None = None
    timezone: Timezone | None = None
    job_role: JobRole | None = None
    onboarded: StrictBool | None = None
    email_digest: StrictBool | None = None
    digest_hour: DigestHour | None = None


class Me(Model):
    user_id: uuid.UUID
    handle: str
    display_name: str
    avatar_url: str | None
    country: str | None
    experience_level: ExperienceLevel | None
    roles: list[str]
    prefs: Prefs
    is_public: bool
    #: GitHub shared an email address (needed for the daily email; the address isn't shown).
    has_email: bool = False
    created_at: datetime


class MePatch(Input):
    """Omit a field to keep it. `country` and `experience_level` accept null to clear them;
    the others can't be null (the schema shows them as non-nullable)."""

    # Constraints sit on the str member: on the union they would also run against None.
    # No control characters: Postgres rejects NUL in text (a 500, found by the contract test).
    display_name: (
        Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")]
        | SkipJsonSchema[None]
    ) = None
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    experience_level: ExperienceLevel | None = None
    is_public: StrictBool | SkipJsonSchema[None] = None
    prefs: PrefsPatch | SkipJsonSchema[None] = None

    @model_validator(mode="after")
    def _no_explicit_nulls(self) -> MePatch:
        for name in ("display_name", "is_public", "prefs"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class RatingPoint(Model):
    ts: datetime
    rating: float


class TrackRating(Model):
    track_slug: str
    track_title: str
    rating: float
    rd: float
    games: int
    history: list[RatingPoint]


class TopicProgress(Model):
    slug: str
    title: str
    solved: int
    total: int


class TrackProgressDetail(Model):
    track_slug: str
    track_title: str
    solved: int
    attempted: int
    total: int
    mastery_pct: int
    topics: list[TopicProgress]


class StreakOut(Model):
    mode: StreakMode
    current: int
    longest: int
    freezes: int
    last_day: date | None
    #: Active days in the heatmap window (oldest first), for the profile's activity grid.
    days: list[date]
    #: On-call leave days in the same window.
    leave_days: list[date] = Field(default_factory=list)
    window_start: date


class AttemptSummary(Model):
    id: uuid.UUID
    track_slug: str
    scenario_slug: str
    scenario_title: str
    difficulty: Difficulty
    mode: AttemptMode
    state: AttemptState
    started_at: datetime
    ended_at: datetime | None
    #: Once settled: the incident score (0..1), the rating change and the minutes to mitigate.
    score: float | None = None
    rating_delta: float | None = None
    mitigation_minutes: float | None = None


class AttemptPage(Model):
    items: list[AttemptSummary]
    next_cursor: str | None


class PlayCheckOut(Model):
    """Can the caller start this scenario now? The same rules as starting it (ADR 013)."""

    allowed: bool
    #: Why not: not_playable, sign_up_required, upgrade_required, active_attempt_exists,
    #: quota_exceeded, capacity or budget_paused.
    reason: str | None = None
    message: str = ""
    #: When the limit lifts on its own (a plan period or the free daily budget resets).
    resets_at: datetime | None = None
    #: The caller's run in progress, when that is what's in the way.
    live_attempt_id: uuid.UUID | None = None
    tier: Literal["guest", "free", "pro", "team"]
    #: Pro would lift this refusal (ADR 025): the briefing links to the plans page.
    upgrade: bool = False


class AttemptIn(Input):
    scenario_slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
    mode: AttemptMode = AttemptMode.GUIDED


class AttemptOut(Model):
    id: uuid.UUID
    scenario_slug: str
    mode: AttemptMode
    state: AttemptState
    started_at: datetime
    active_at: datetime | None
    ended_at: datetime | None
    #: When the sandbox is torn down unless extended (set once it is up).
    expires_at: datetime | None


ToolId = Literal["overview", "logs", "terminal", "database", "cache", "code", "deploys", "war_room"]


class PageOut(Model):
    severity: Literal["SEV1", "SEV2", "SEV3", "SEV4"]
    title: str


class SloTarget(Model):
    lt: float | None = None
    gt: float | None = None


class HintOut(Model):
    tier: int
    text: str


class WorkspaceOut(Model):
    """Everything the incident workspace needs to render before the live streams connect."""

    attempt: AttemptOut
    scenario_title: str
    track_slug: str
    difficulty: Difficulty
    page: PageOut | None
    unlocked_tools: list[ToolId]
    #: Metrics the telemetry stream carries, and the SLO the charts draw.
    metrics: list[str]
    slo: dict[str, SloTarget]
    #: Services whose source the player can edit and deploy.
    deployable: list[str]
    #: The practice system's name, as its shell prompt shows it (oncall@<host>).
    host: str
    hints_total: int
    hints: list[HintOut]
    extend_minutes: int
    extends_left: int
    #: Minutes without player activity before the sandbox is torn down (warn before it).
    idle_minutes: int
    gateway_url: str


class TicketIn(Input):
    kind: Literal["terminal", "telemetry"]


class TicketOut(Model):
    ticket: str
    url: str
    expires_in: int


class MessageIn(Input):
    text: str = Field(min_length=1, max_length=1000)


class NudgeOut(Model):
    """A guided-mode nudge (AI): a sentence or two toward the next step."""

    text: str


class MitigationOut(Model):
    """A "declare mitigated" claim, scored against the real state the workflow detected."""

    declared: bool
    real_state: AttemptState
    correct: bool


class ServiceStatus(Model):
    name: str
    state: str | None
    health: str | None
    restarts: int
    oom_killed: bool
    started_at: str | None


class StatusOut(Model):
    services: list[ServiceStatus]


class FilesOut(Model):
    service: str
    files: list[str]


class FileOut(Model):
    service: str
    path: str
    content: str


class FileIn(Input):
    content: str = Field(max_length=256 * 1024)


class FileSaved(Model):
    service: str
    path: str
    saved: bool


class Commit(Model):
    sha: str
    short: str
    author: str
    at: int
    message: str


class DeployHistoryOut(Model):
    service: str
    commits: list[Commit]
    live: str | None
    live_dirty: bool


class DeployChangesOut(Model):
    """What one deploy changed: the commit, its files and its diff."""

    service: str
    sha: str
    short: str
    author: str
    at: int
    message: str
    files: list[str]
    diff: str


class DeployIn(Input):
    service: str | None = Field(default=None, max_length=40)


class RollbackIn(Input):
    service: str | None = Field(default=None, max_length=40)
    ref: str = Field(pattern=r"^[0-9a-f]{4,40}$")


class RestartIn(Input):
    service: str = Field(max_length=40)


class DeployOut(Model):
    ok: bool
    sha: str
    message: str
    log: str


class RestartOut(Model):
    message: str


class DbStatement(Model):
    query: str
    calls: int
    mean_ms: float
    total_ms: float
    rows: int


class DbConnections(Model):
    state: str
    n: int


class DbSession(Model):
    pid: int
    user: str | None
    state: str | None
    wait_event_type: str | None
    wait_event: str | None
    seconds: float | None
    query: str | None
    blocked_by: list[int]


class DbInsightsOut(Model):
    max_connections: int
    connections: list[DbConnections]
    top: list[DbStatement]
    active: list[DbSession]


class QueryIn(Input):
    sql: str = Field(min_length=1, max_length=4000)


Cell = str | int | float | bool | None


class QueryOut(Model):
    columns: list[str] = Field(default_factory=list)
    rows: list[list[Cell]] = Field(default_factory=list)
    truncated: bool = False
    ms: float | None = None
    error: str | None = None


class CacheStats(Model):
    hits: int
    misses: int
    hit_rate: float | None
    ops_per_sec: int
    used_memory: int
    maxmemory: int
    evicted_keys: int
    keys: int
    clients: int


class CacheKey(Model):
    key: str
    ttl: int


class AskedKey(Model):
    key: str
    count: int
    exists: bool


class CacheOut(Model):
    stats: CacheStats
    keys: list[CacheKey]
    asked: list[AskedKey]
    window_s: float


class Quota(Model):
    used: float
    limit: int
    period: Literal["day", "week", "ever"]
    resets_at: datetime | None


class UsageOut(Model):
    """What the caller may still start (ADR 013). Guests are reported per guest token."""

    tier: Literal["guest", "free", "pro", "team"]
    live_starts: Quota
    sandbox_minutes: Quota
    session_minutes: int
    idle_minutes: int
    #: Free sandboxes are paused (daily budget spent, or switched off); cards and case files
    #: stay open.
    free_paused: bool


class ClaimGuestIn(Input):
    guest_token: str = Field(min_length=20, max_length=2000)


class ClaimGuestOut(Model):
    claimed: int


class GuestTokenOut(Model):
    token: str
    expires_at: datetime


class QuickfireBestOut(Model):
    """Quick Fire on a profile: the rating and the best scores (ADR 026)."""

    rating: float
    runs: int
    best_3m: int
    best_5m: int


class PublicProfile(Model):
    handle: str
    display_name: str
    avatar_url: str | None
    created_at: datetime
    resolved: int
    ratings: list[TrackRating]
    #: None until the player has finished a signed-in Quick Fire run.
    quickfire: QuickfireBestOut | None = None
    #: Real outages they've fixed (9D), oldest first.
    real_outages: list[RealOutageSolvedOut] = Field(default_factory=list)


# -------------------------------------------------------------------------- admin


#: Lifecycle actions (devgrill.domain.admin.Action), as the API names them.
ScenarioAction = Literal["submit", "send_back", "publish", "retire", "restore"]


class AdminScenario(Model):
    slug: str
    title: str
    track_slug: str
    difficulty: Difficulty
    status: ScenarioStatus
    version: int | None
    attempts: int
    resolved: int
    updated_at: datetime
    #: What the caller may do to it now (devgrill.domain.admin), for the console's buttons.
    actions: list[ScenarioAction] = Field(default_factory=list)
    #: The current version's validation report, if one was attached: passed or not.
    report_ok: bool | None = None


class AdminScenarioPage(Model):
    items: list[AdminScenario]
    next_cursor: str | None


class AdminMe(Model):
    roles: list[str]
    permissions: list[str]


class LifecycleIn(Input):
    #: Why (shown in the audit log); required when sending a scenario back.
    note: str | None = Field(default=None, max_length=500)


class ValidationReportOut(Model):
    slug: str
    version: int | None
    report: dict[str, Any] | None


class ScenarioAnalytics(Model):
    slug: str
    title: str
    status: ScenarioStatus
    est_minutes: int
    attempts: int
    solve_rate: float
    abandon_rate: float
    median_minutes: float | None
    hints_per_attempt: float
    #: How far play has moved the scenario's rating from where it started (1500).
    rating_drift: float
    flags: list[str]


class AdminUser(Model):
    user_id: uuid.UUID
    handle: str
    display_name: str
    roles: list[str]
    #: The plan in force now (an expired grant reads free).
    plan: str
    #: When a granted plan runs out (None: it doesn't, or free).
    plan_until: datetime | None = None
    attempts: int
    last_active: date | None
    created_at: datetime


class RolesIn(Input):
    roles: list[Role] = Field(max_length=4)


GrantablePlan = Literal["free", "pro"]
Handle = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$")]


class PlanGrantIn(Input):
    """Give a user a plan until the end of `until` (India time), or for good; free takes a
    grant away. `note` says why (playtester, founder, a cohort) and goes in the audit log."""

    plan: GrantablePlan
    until: date | None = None
    note: str = Field(min_length=1, max_length=200)


class PlanGrantManyIn(PlanGrantIn):
    handles: list[Handle] = Field(min_length=1, max_length=50)


class PlanGrantManyOut(Model):
    granted: list[str]
    #: Handles with no DevGrill profile (they haven't signed in yet).
    unknown: list[str]


class PlanGrantOut(Model):
    user_id: uuid.UUID
    handle: str
    display_name: str
    plan: str
    valid_until: datetime | None
    #: False once valid_until has passed: the user is on free again.
    active: bool
    note: str | None
    granted_by: str | None
    updated_at: datetime


class AuditEntry(Model):
    id: int
    ts: datetime
    actor: str | None
    action: str
    target: str
    data: dict[str, Any]


# ------------------------------------------------------------------------ internal


class ProfileHookIn(Input):
    """Sent by the web app's Better Auth hook after a user is created or signs in."""

    user_id: uuid.UUID
    login: str | None = Field(default=None, max_length=39)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    image: HttpUrl | None = None
    #: GitHub's numeric account id: admin roles are granted by it, never by the login.
    github_id: str | None = Field(default=None, pattern=r"^\d{1,20}$")


class ProfileHookOut(Model):
    user_id: uuid.UUID
    handle: str
    created: bool


class UserDeleteIn(Input):
    """Sent by the web app's Better Auth hook just before it deletes the sign-in (ADR 022)."""

    user_id: uuid.UUID


class UserDeleteOut(Model):
    profile_deleted: bool
    attempts: int
    recordings: int
    recordings_failed: int


# ------------------------------------------------------------------------- admin: AI (phase 6)


class AiFeatureCostOut(Model):
    feature: str
    calls: int
    errors: int
    cost_usd: float
    input_tokens: int
    output_tokens: int
    p95_latency_ms: int | None


class AiDayOut(Model):
    day: date
    calls: int
    cost_usd: float


class AiCostsOut(Model):
    """Model spend (llm_calls): today against the budget, the last 14 days, the last 7 by
    feature, and the average cost of an attempt that used AI."""

    budget_usd: float
    spent_today_usd: float
    days: list[AiDayOut]
    features: list[AiFeatureCostOut]
    per_attempt_usd: float | None


class ApproachCandidateOut(Model):
    id: uuid.UUID
    attempt_id: uuid.UUID
    summary: str
    status: Literal["open", "promoted", "dismissed"]
    created_at: datetime


class ApproachCandidateGroupOut(Model):
    """Similar unrecognised fixes of one scenario (embedding similarity)."""

    scenario_slug: str
    scenario_title: str
    candidates: list[ApproachCandidateOut]


class ApproachCandidateIn(Input):
    status: Literal["promoted", "dismissed"]


# --------------------------------------------------------------- debrief, postmortem (phase 5)


class ScoreOut(Model):
    """Components in [0, 1]. `incident` drives ratings; `total` adds the postmortem (phase 6)."""

    incident: float
    total: float | None
    mitigation_time: float
    resolution: float
    communication: float
    postmortem: float | None
    hints_penalty: float
    par_minutes: int
    mitigation_minutes: float | None
    verify_runs: int
    status_updates: int
    hints_used: int
    weights: dict[str, float]


class RatingChangeOut(Model):
    track_slug: str
    track_title: str
    before: float
    after: float
    delta: float
    #: The result the rating expected (0..1) and the one achieved.
    expected: float
    outcome: float


class ProbeResultOut(Model):
    key: str
    title: str
    how: str
    kind: str
    passed: bool | None
    detail: str = ""
    measured: dict[str, float | None] = Field(default_factory=dict)
    target: dict[str, SloTarget] = Field(default_factory=dict)
    seconds: float | None = None


class VerifyRunOut(Model):
    id: uuid.UUID
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    resolution: float
    probes: list[ProbeResultOut]


class ReplayEntryOut(Model):
    at_s: float
    text: str
    mark: Literal["clue", "lost", "hint"] | None = None
    note: str | None = None
    #: The event behind this line (the coach note cites it as [e<id>]).
    event_id: int | None = None


class DebriefApproachOut(Model):
    key: str
    name: str
    outcome: ApproachOutcome
    idea_md: str
    pros: list[str]
    cons: list[str]
    patch: str | None
    yours: bool
    #: Share of this scenario's resolved attempts that used it, 0-100.
    share: int


class NextDrillOut(Model):
    slug: str
    title: str
    track_slug: str
    difficulty: Difficulty
    est_minutes: int


class MasteryOut(Model):
    """Share of the track's published scenarios resolved, 0-100, before and after."""

    before: int
    after: int


class CoachNoteOut(Model):
    """The AI coach's note on this attempt. It cites replay lines as [e<event_id>]."""

    text: str
    cites: list[int]


class ApproachNoteOut(Model):
    """How the approach was recognised: by the scenario's rules, or by the AI (with why)."""

    source: Literal["rules", "ai"]
    confidence: float | None = None
    #: The AI's reading of the change; shown once the scenario is resolved (spoilers).
    rationale: str | None = None


class CriterionReviewOut(Model):
    key: str
    description: str
    score: int
    max: int
    #: Quotes from the postmortem that back the score (checked word for word).
    evidence: list[str]
    reason: str
    #: The judge gave credit without a real quote, so the score was halved.
    unsupported: bool


class PostmortemReviewOut(Model):
    """The AI review of a submitted postmortem (ADR 016)."""

    status: Literal["pending", "graded", "failed", "unavailable"]
    #: Why it is unavailable or failed, in words for the player.
    detail: str | None = None
    #: Unavailable because of the free plan's allowance, which Pro lifts (ADR 025).
    upgrade: bool = False
    criteria: list[CriterionReviewOut] = Field(default_factory=list)
    total: int | None = None
    max: int | None = None
    #: The score's postmortem component (0..1), blame penalty included.
    fraction: float | None = None
    blameless: bool | None = None
    #: Sentences that blame people, quoted.
    blame: list[str] = Field(default_factory=list)
    feedback: str | None = None
    graded_at: datetime | None = None


# --------------------------------------------------------------------------- plans

PeriodName = Literal["day", "week", "ever"]


class PlanLimitsOut(Model):
    """A plan's limits (ADR 013), straight from the code the API enforces."""

    live_access: Literal["tutorial", "free", "all"]
    concurrent_sandboxes: int
    live_starts: int
    live_starts_period: PeriodName
    sandbox_minutes: int
    sandbox_minutes_period: PeriodName
    ttl_minutes: int
    idle_minutes: int
    extend_minutes: int
    max_extends: int
    ai_messages_per_day: int
    postmortem_reviews: int
    postmortem_reviews_period: PeriodName


class PlanOut(Model):
    tier: Literal["free", "pro"]
    limits: PlanLimitsOut


class PlansOut(Model):
    """The plans page: what each plan includes. Nothing is on sale until billing (Track H)."""

    plans: list[PlanOut]
    on_sale: bool
    #: Live drills that can be played today, and how many of them the free plan includes.
    live_drills: int
    free_live_drills: int


class AllowanceOut(Quota):
    """One limit and how much of it is used in its current period (resets_at: None for ever)."""

    key: Literal["live_starts", "sandbox_minutes", "ai_messages", "postmortem_reviews"]


class MyPlanOut(Model):
    tier: Literal["free", "pro", "team"]
    #: When a granted plan runs out (None: it doesn't).
    valid_until: datetime | None
    limits: PlanLimitsOut
    allowances: list[AllowanceOut]
    on_sale: bool


# --------------------------------------------------------------------------- Quick Fire


AnswerKey = Literal["a", "b", "c", "d"]


class QuickfireOptionOut(Model):
    key: str
    text: str


class QuickfireCardOut(Model):
    """A card as the player sees it: never the answer."""

    id: uuid.UUID
    track_slug: str
    track_title: str
    kind: QuickfireKind
    prompt: str
    evidence: list[str]
    options: list[QuickfireOptionOut]


class QuickfireDeck(Model):
    cards: list[QuickfireCardOut]


class QuickfireAnswerIn(Input):
    choice: AnswerKey


class QuickfireAnswerOut(Model):
    card_id: uuid.UUID
    correct: bool
    answer: str
    explanation_md: str


QuickfireLength = Literal["3m", "5m"]
TrackSlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)]


class QuickfireRunIn(Input):
    """Start a run: 3 or 5 minutes, on one track or all of them (ADR 026)."""

    length: QuickfireLength = "3m"
    track: TrackSlug | None = None


class QuickfireServedOut(Model):
    """The card to answer now, and its place in the run (send it back with the answer)."""

    position: int
    card: QuickfireCardOut


class QuickfireMissOut(Model):
    """A card answered wrong, to learn from on the results screen."""

    track_title: str
    prompt: str
    evidence: list[str]
    picked: str
    answer: str
    explanation_md: str


class QuickfireSummaryOut(Model):
    answered: int
    right: int
    points: int
    best_streak: int
    end_reason: Literal["time", "strikes", "deck", "replaced"]
    #: Signed-in runs only: the Quick Fire rating before and after this run.
    rating_before: float | None = None
    rating_after: float | None = None
    #: The best score this player had for this length before the run (None: first run).
    best_before: int | None = None
    personal_best: bool = False
    missed: list[QuickfireMissOut] = Field(default_factory=list)


class QuickfireRunOut(Model):
    id: uuid.UUID
    length: QuickfireLength
    track_slug: str | None
    track_title: str | None
    started_at: datetime
    #: The server's deadline. Clients count down from it, corrected by `server_now`.
    ends_at: datetime
    server_now: datetime
    right: int
    wrong: int
    strikes_left: int
    streak: int
    points: int
    #: The card to answer now; None once the run is over.
    current: QuickfireServedOut | None
    finished: bool
    summary: QuickfireSummaryOut | None = None


class QuickfireRunAnswerIn(Input):
    position: int = Field(ge=0, le=500)
    choice: AnswerKey


class QuickfireRunAnswerOut(Model):
    result: QuickfireAnswerOut
    #: Points this answer earned (right, quick, and in a row).
    earned: int
    run: QuickfireRunOut


class QuickfireRecentOut(Model):
    id: uuid.UUID
    length: QuickfireLength
    track_title: str | None
    right: int
    points: int
    finished_at: datetime


class QuickfireStatsOut(Model):
    """A player's Quick Fire rating, personal bests and recent runs."""

    rating: float | None
    rd: float | None
    runs: int
    best_3m: int
    best_5m: int
    recent: list[QuickfireRecentOut]


class QuickfireShareOut(Model):
    """A finished run for its share card: score only, never who played or which cards."""

    length: QuickfireLength
    track_title: str | None
    right: int
    points: int
    best_streak: int
    played_on: date


class CalibrationAnswer(Input):
    card_id: uuid.UUID
    choice: AnswerKey


class OnboardingIn(Input):
    experience_level: ExperienceLevel
    job_role: JobRole | None = None
    #: The calibration cards answered (none if skipped); at most one counts per track.
    answers: list[CalibrationAnswer] = Field(default_factory=list, max_length=12)


class OnboardingOut(Model):
    me: Me
    results: list[QuickfireAnswerOut]
    #: Tracks that got a starting rating (tracks already rated by play keep theirs).
    seeded_tracks: list[str]


class LeaveOut(Model):
    #: Booked leave from today on.
    days: list[date]


class LeaveIn(Input):
    """The leave from today on, replacing what was booked (past leave can't change)."""

    days: list[date] = Field(max_length=31)


class EmailPauseOut(Model):
    paused: bool


class ShareCardOut(Model):
    """A resolved attempt, spoiler-free, for its share card. Nothing about the player."""

    scenario_title: str
    scenario_slug: str
    track_slug: str
    difficulty: Difficulty
    #: From the alert to the verified fix.
    resolved_in_s: int
    hints_used: int
    #: Set when it was that day's Daily drill (the IST calendar day).
    daily_on: date | None = None


class DebriefOut(Model):
    attempt: AttemptOut
    scenario_title: str
    track_slug: str
    track_title: str
    #: False until the worker has settled the attempt (a few seconds after it ends).
    settled: bool
    score: ScoreOut | None
    rating: RatingChangeOut | None
    mastery: MasteryOut | None
    verify: VerifyRunOut | None
    #: The approach recognised in this attempt, if any.
    approach_key: str | None
    #: Known approaches; None until the player has resolved this scenario (spoilers).
    approaches: list[DebriefApproachOut] | None
    replay: list[ReplayEntryOut]
    next: list[NextDrillOut]
    postmortem: Literal["none", "draft", "submitted"]
    #: AI extras (ADR 016); None when AI was off or hasn't run yet.
    coach: CoachNoteOut | None = None
    approach_note: ApproachNoteOut | None = None
    review: PostmortemReviewOut | None = None
    #: A real outage (9D): what really happened, once the run is over.
    real_outage: RealOutageRevealOut | None = None


PostmortemSection = Literal["summary", "impact", "cause", "actions"]


class PostmortemOut(Model):
    scenario_title: str
    sections: dict[PostmortemSection, str]
    #: The incident's timeline from the trail; added to the document when it is submitted.
    timeline: list[str]
    submitted_at: datetime | None
    updated_at: datetime | None
    #: The AI review, once submitted.
    review: PostmortemReviewOut | None = None


class PostmortemIn(Input):
    sections: dict[PostmortemSection, Annotated[str, Field(max_length=4000)]]


# ---------------------------------------------------------------------------- case files

CaseQuestionKey = Literal["root_cause", "mitigation", "fix"]
CaseOptionKey = Literal["a", "b", "c", "d"]


class CaseFileSummary(Model):
    slug: str
    title: str
    summary: str
    track_slug: str
    track_title: str
    difficulty: Difficulty
    page: PageOut | None
    #: The caller's score, once they have answered (signed in only).
    score: int | None


class CaseFileList(Model):
    items: list[CaseFileSummary]


class CaseOptionOut(Model):
    key: CaseOptionKey
    text: str


class CaseQuestionOut(Model):
    key: CaseQuestionKey
    prompt: str
    options: list[CaseOptionOut]


class CaseBeatOut(Model):
    """A teammate's message, so many seconds after the page."""

    at_s: int
    persona: str
    say: str


class CaseAnswerOut(Model):
    key: CaseQuestionKey
    choice: str
    correct: bool
    answer: CaseOptionKey
    explanation_md: str


class CaseClueOut(Model):
    """Where the evidence showed it."""

    panel: Literal["deploys", "logs", "database", "cache", "code", "commands"]
    note: str


class CaseResultOut(Model):
    score: int
    answers: list[CaseAnswerOut]
    clues: list[CaseClueOut]
    #: Whether the write-up can be reviewed: not by guests, nor when the plan or AI rules it out.
    review: Literal["available", "sign_in", "off", "done"]
    write_up: str | None
    review_note: str | None


class CaseFileOut(CaseFileSummary):
    story: str
    #: The panels this recording can show.
    tools: list[str]
    metrics: list[str]
    slo: dict[str, SloTarget]
    deployable: list[str]
    host: str
    duration_s: float
    breached_after_s: float
    beats: list[CaseBeatOut]
    questions: list[CaseQuestionOut]
    #: The caller's result, once they have answered.
    result: CaseResultOut | None


class CaseAnswersIn(Input):
    root_cause: CaseOptionKey
    mitigation: CaseOptionKey
    fix: CaseOptionKey


class CaseReviewIn(Input):
    write_up: str = Field(min_length=20, max_length=2000)


class CaseReviewOut(Model):
    write_up: str
    note: str


class CaseSampleOut(Model):
    t: float
    values: dict[str, float | None]


class CaseLogLineOut(Model):
    t: float
    service: str
    line: str


class CaseCommandOut(Model):
    title: str
    service: str
    command: str
    output: str
    ok: bool


class CaseEvidenceOut(Model):
    """The recording. `recorded_at` is when the load started; `t` counts from there. The other
    shapes are what the workspace's panels get from a live sandbox."""

    recorded_at: float
    duration_s: float
    breached_after_s: float
    samples: list[CaseSampleOut]
    logs: list[CaseLogLineOut]
    status: list[ServiceStatus]
    deploys: dict[str, DeployHistoryOut]
    changes: dict[str, DeployChangesOut]
    files: dict[str, dict[str, str]]
    db: DbInsightsOut | None
    db_rates: dict[str, float]
    cache: CacheOut | None
    commands: list[CaseCommandOut]


# ------------------------------------------------------------- drill feedback (phase 8)

Score = Annotated[int, Field(ge=1, le=5)]


class DrillFeedbackIn(Input):
    """A player's read of a drill once it's over: 1 (not at all) to 5 (completely)."""

    story_clear: Score
    clues_fair: Score
    check_fair: Score
    note: str | None = Field(default=None, max_length=2000)


class DrillFeedbackOut(Model):
    story_clear: int
    clues_fair: int
    check_fair: int
    note: str | None
    updated_at: datetime


class FeedbackNote(Model):
    note: str
    story_clear: int
    clues_fair: int
    check_fair: int
    at: datetime


class DrillFeedbackSummary(Model):
    """Per drill, for the playtest: how many answered, the mean of each question, the notes."""

    slug: str
    title: str
    responses: int
    story_clear: float
    clues_fair: float
    check_fair: float
    notes: list[FeedbackNote]
