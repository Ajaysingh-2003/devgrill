"""Real outages (9D, ADR 027): candidates, what each player has been shown, and the schedule."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.domain.enums import AttemptState, ScenarioStatus, TrackStatus
from devgrill.domain.real_outages import Candidate
from devgrill.domain.spec import RealOutageSpec
from devgrill.infra.models import (
    Attempt,
    OutageDelivery,
    OutageSchedule,
    Scenario,
    ScenarioVersion,
    Track,
)

#: Ended in a way that counts as having played a drill (not failed on our side).
_FINISHED = (AttemptState.RESOLVED, AttemptState.EXPIRED, AttemptState.ABANDONED)


@dataclass(frozen=True, slots=True)
class Outage:
    scenario: Scenario
    track_slug: str
    spec: RealOutageSpec
    published_at: datetime


def _published() -> object:
    return (
        select(Scenario, Track.slug, ScenarioVersion.spec, ScenarioVersion.published_at)
        .join(Track, Track.id == Scenario.track_id)
        .join(ScenarioVersion, ScenarioVersion.id == Scenario.current_version_id)
        .where(
            Scenario.real_outage.is_(True),
            Scenario.status == ScenarioStatus.PUBLISHED,
            Track.status == TrackStatus.PUBLISHED,
        )
    )


def _outage(row: tuple[Scenario, str, dict, datetime | None]) -> Outage:
    scenario, track_slug, spec, published_at = row
    return Outage(
        scenario,
        track_slug,
        RealOutageSpec.model_validate(spec["real_outage"]),
        published_at or scenario.created_at,
    )


async def published(session: AsyncSession) -> list[Outage]:
    rows = await session.execute(_published())  # type: ignore[arg-type]
    return [_outage(r) for r in rows.tuples().all()]  # type: ignore[arg-type]


async def by_scenario(session: AsyncSession, scenario_id: uuid.UUID) -> Outage | None:
    row = (
        await session.execute(_published().where(Scenario.id == scenario_id))  # type: ignore[attr-defined]
    ).first()
    return _outage(tuple(row)) if row is not None else None  # type: ignore[arg-type]


async def solved_ids(session: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    rows = await session.scalars(
        select(ScenarioVersion.scenario_id)
        .join(Attempt, Attempt.scenario_version_id == ScenarioVersion.id)
        .where(Attempt.user_id == user_id, Attempt.state == AttemptState.RESOLVED)
        .distinct()
    )
    return set(rows.all())


async def candidates(
    session: AsyncSession, user_id: uuid.UUID, outages: list[Outage]
) -> list[Candidate]:
    shown = {
        d.scenario_id: d.last_shown_at
        for d in await session.scalars(
            select(OutageDelivery).where(OutageDelivery.user_id == user_id)
        )
    }
    solved = await solved_ids(session, user_id)
    return [
        Candidate(
            scenario_id=o.scenario.id,
            published_at=o.published_at,
            last_shown_at=shown.get(o.scenario.id),
            solved=o.scenario.id in solved,
        )
        for o in outages
    ]


async def finished_drills(session: AsyncSession, user_id: uuid.UUID) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Attempt)
            .where(Attempt.user_id == user_id, Attempt.state.in_(_FINISHED))
        )
        or 0
    )


async def schedule(session: AsyncSession, user_id: uuid.UUID) -> OutageSchedule | None:
    return await session.get(OutageSchedule, user_id, with_for_update=True)


async def start_schedule(
    session: AsyncSession, user_id: uuid.UUID, next_on: date
) -> OutageSchedule:
    await session.execute(
        insert(OutageSchedule).values(user_id=user_id, next_on=next_on).on_conflict_do_nothing()
    )
    row = await session.get(OutageSchedule, user_id, with_for_update=True, populate_existing=True)
    assert row is not None
    return row


async def record_shown(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    scenario_id: uuid.UUID,
    today: date,
    next_on: date,
) -> None:
    """Remember the showing, and set the next due day (the caller holds the schedule's lock)."""
    stmt = insert(OutageDelivery).values(user_id=user_id, scenario_id=scenario_id)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["user_id", "scenario_id"],
            set_={
                "last_shown_at": func.now(),
                "times_shown": OutageDelivery.times_shown + 1,
            },
        )
    )
    await session.execute(
        insert(OutageSchedule)
        .values(user_id=user_id, next_on=next_on, last_shown_on=today)
        .on_conflict_do_update(
            index_elements=["user_id"], set_={"next_on": next_on, "last_shown_on": today}
        )
    )


async def delivered(session: AsyncSession, user_id: uuid.UUID, scenario_id: uuid.UUID) -> bool:
    found = await session.scalar(
        select(OutageDelivery.user_id).where(
            OutageDelivery.user_id == user_id, OutageDelivery.scenario_id == scenario_id
        )
    )
    return found is not None


async def pull_in_everyone(session: AsyncSession, window_days: int) -> int:
    """A new outage is out: every scheduled player's next day moves to within `window_days`
    (each a random day), unless it was already sooner."""
    result = await session.execute(
        update(OutageSchedule).values(
            next_on=func.least(
                OutageSchedule.next_on,
                text(f"current_date + floor(random() * {int(window_days) + 1})::int"),
            )
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


@dataclass(frozen=True, slots=True)
class Solved:
    outage: Outage
    resolved_at: datetime
    minutes: float
    hints: int


async def solved_by(session: AsyncSession, user_id: uuid.UUID) -> list[Solved]:
    """Each real outage the player has fixed, with their first fix's time and hints."""
    outages = {o.scenario.id: o for o in await published(session)}
    if not outages:
        return []
    first = (
        select(
            ScenarioVersion.scenario_id,
            Attempt.resolved_at,
            Attempt.active_at,
            Attempt.started_at,
            Attempt.hints_used,
            func.row_number()
            .over(partition_by=ScenarioVersion.scenario_id, order_by=Attempt.resolved_at)
            .label("n"),
        )
        .join(ScenarioVersion, ScenarioVersion.id == Attempt.scenario_version_id)
        .where(
            and_(
                Attempt.user_id == user_id,
                Attempt.state == AttemptState.RESOLVED,
                ScenarioVersion.scenario_id.in_(list(outages)),
            )
        )
        .subquery()
    )
    rows = await session.execute(select(first).where(first.c.n == 1).order_by(first.c.resolved_at))
    out = []
    for scenario_id, resolved_at, active_at, started_at, hints, _ in rows.all():
        began = active_at or started_at
        out.append(
            Solved(
                outages[scenario_id],
                resolved_at,
                round(max(0.0, (resolved_at - began).total_seconds()) / 60, 1),
                int(hints or 0),
            )
        )
    return out
