"""Plans (ADR 013, ADR 025): what each plan includes, and the caller's own plan and usage.

Both read the limits the API enforces (devgrill.domain.entitlements), so the plans page and
the settings meters can't drift from what a start, a teammate reply or a review checks.
Nothing is on sale until billing (Track H); Pro is granted by an admin meanwhile.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from typing import Final

from fastapi import APIRouter, Request, Response

from devgrill.domain import entitlements as policy
from devgrill.domain.enums import Access
from devgrill.infra.repositories import attempts as repo
from devgrill.infra.repositories import casefiles, catalog, plans
from devgrill_api import assist
from devgrill_api.deps import SessionDep, User
from devgrill_api.routers.attempts import _usage
from devgrill_api.schemas import AllowanceOut, MyPlanOut, PlanLimitsOut, PlanOut, PlansOut

router = APIRouter(tags=["plans"])

#: Track H turns this on with billing. Until then the plans page says Pro isn't for sale.
ON_SALE: Final = False
PUBLIC: Final[tuple[policy.Tier, ...]] = ("free", "pro")


def _limits(limits: policy.PlanLimits) -> PlanLimitsOut:
    fields = dataclasses.asdict(limits)
    fields.pop("budgeted")  # an operator detail, not part of the offer
    return PlanLimitsOut.model_validate(fields)


@router.get("/plans", response_model=PlansOut)
async def list_plans(session: SessionDep, response: Response) -> PlansOut:
    """What the free plan and Pro include (public)."""
    response.headers["Cache-Control"] = "public, max-age=300"
    drills = await catalog.scenarios(session, order_by_difficulty=True)
    playable = [row for row in drills if row.playable]
    return PlansOut(
        plans=[PlanOut(tier=t, limits=_limits(policy.limits_for(t))) for t in PUBLIC],  # type: ignore[arg-type]
        on_sale=ON_SALE,
        live_drills=len(playable),
        free_live_drills=sum(1 for r in playable if Access(r.scenario.access) is Access.FREE),
    )


@router.get("/me/plan", response_model=MyPlanOut, tags=["me"])
async def my_plan(
    request: Request, response: Response, session: SessionDep, user: User
) -> MyPlanOut:
    """The caller's plan, its limits, and how much of each is used in its current period."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    plan, row = await plans.current(session, user.id, now)
    tier: policy.Tier = plan.value  # type: ignore[assignment]
    limits = policy.limits_for(tier, row.limits if row is not None else None)
    used = await _usage(session, repo.Owner(user_id=user.id), limits, now)
    reviews = await casefiles.reviews_used(
        session, user.id, policy.period_start(now, limits.postmortem_reviews_period)
    )
    # The same counter the teammate replies and nudges spend.
    messages = await assist.allowance_used(request.app.state.valkey, f"user:{user.id}", now)

    def allowance(key: str, amount: float, limit: int, period: policy.Period) -> AllowanceOut:
        return AllowanceOut(
            key=key,  # type: ignore[arg-type]
            used=round(min(amount, limit), 1),
            limit=limit,
            period=period,
            resets_at=policy.next_rollover(now, period),
        )

    return MyPlanOut(
        tier=tier,  # type: ignore[arg-type]
        valid_until=row.valid_until if row is not None and plan.value != "free" else None,
        limits=_limits(limits),
        allowances=[
            allowance(
                "live_starts", used.starts_in_period, limits.live_starts, limits.live_starts_period
            ),
            allowance(
                "sandbox_minutes",
                used.minutes_in_period,
                limits.sandbox_minutes,
                limits.sandbox_minutes_period,
            ),
            allowance("ai_messages", messages, limits.ai_messages_per_day, "day"),
            allowance(
                "postmortem_reviews",
                reviews,
                limits.postmortem_reviews,
                limits.postmortem_reviews_period,
            ),
        ],
        on_sale=ON_SALE,
    )
