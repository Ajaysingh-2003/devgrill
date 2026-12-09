"""Real outages (9D, ADR 027): the modal that brings each player a real company's outage on a
day they can't predict, and who may open one.

A real outage is a drill rebuilt from a public outage write-up. It's never listed, searched or
in the Daily; its briefing and start are open only to players it has been shown to (and the
content console). Pro plays it; free players see the same modal with an upgrade link.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Response

from devgrill.domain import entitlements as policy
from devgrill.domain import real_outages as rules
from devgrill.domain.streaks import DEFAULT_TIMEZONE, activity_day
from devgrill.infra.repositories import attempts as attempt_repo
from devgrill.infra.repositories import outages as repo
from devgrill_api.deps import CurrentUser, SessionDep, User
from devgrill_api.errors import AppError
from devgrill_api.real_outages import intro
from devgrill_api.routers.attempts import _tier_and_limits
from devgrill_api.schemas import OutagePageOut, OutagePageResult

router = APIRouter(tags=["outages"])


def _today(user: CurrentUser, now: datetime) -> Any:
    return activity_day(now, str(user.profile.prefs.get("timezone") or DEFAULT_TIMEZONE))


@router.get("/me/outage-page", response_model=OutagePageResult, tags=["me"])
async def outage_page(user: User, session: SessionDep, response: Response) -> OutagePageResult:
    """The real outage due for the caller today, or none. Looking doesn't count as showing:
    the modal reports that with POST .../shown when it opens."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    today = _today(user, now)
    signed_up_on = activity_day(user.profile.created_at)
    finished = await repo.finished_drills(session, user.id)
    if not rules.eligible(signed_up_on=signed_up_on, today=today, finished_drills=finished):
        return OutagePageResult(outage=None)
    schedule = await repo.schedule(session, user.id)
    if schedule is None:
        schedule = await repo.start_schedule(
            session, user.id, rules.first_due(today, secrets.SystemRandom())
        )
    if not rules.due(today, schedule.next_on, schedule.last_shown_on):
        return OutagePageResult(outage=None)
    outages = await repo.published(session)
    chosen = rules.pick(await repo.candidates(session, user.id, outages))
    if chosen is None:
        return OutagePageResult(outage=None)
    outage = next(o for o in outages if o.scenario.id == chosen)
    tier, _ = await _tier_and_limits(session, attempt_repo.Owner(user_id=user.id))
    playable = tier in ("pro", "team")
    return OutagePageResult(
        outage=OutagePageOut(
            **intro(outage.spec).model_dump(),
            slug=outage.scenario.slug,
            track_slug=outage.track_slug,
            playable=playable,
            upgrade=not playable and policy.upgrade_helps(tier, "upgrade_required"),
        )
    )


@router.post("/me/outage-page/{slug}/shown", status_code=204, tags=["me"])
async def outage_shown(slug: str, user: User, session: SessionDep) -> Response:
    """The modal opened: remember it, which also lets the player open the drill, and set the
    next due day. A second call the same day changes nothing."""
    now = datetime.now(UTC)
    today = _today(user, now)
    outage = next((o for o in await repo.published(session) if o.scenario.slug == slug), None)
    if outage is None:
        raise AppError(404, "outage_not_found", "There's no such real outage.")
    schedule = await repo.schedule(session, user.id)
    if (
        schedule is not None
        and schedule.last_shown_on == today
        and await repo.delivered(session, user.id, outage.scenario.id)
    ):
        return Response(status_code=204)
    await repo.record_shown(
        session,
        user_id=user.id,
        scenario_id=outage.scenario.id,
        today=today,
        next_on=rules.next_due(today, secrets.SystemRandom()),
    )
    return Response(status_code=204)
