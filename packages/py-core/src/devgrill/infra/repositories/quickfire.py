"""Quick Fire: cards from published tracks, runs and their ratings (ADR 026), and the
onboarding calibration's ratings."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.domain import quickfire as qf
from devgrill.domain.enums import TrackStatus
from devgrill.domain.glicko2 import Rating
from devgrill.domain.ratings import as_dict
from devgrill.infra.models import (
    QuickfireCard,
    QuickfireRating,
    QuickfireRun,
    QuickfireRunCard,
    SkillRating,
    Track,
)
from devgrill.infra.repositories.attempts import Owner


async def deck(
    session: AsyncSession, *, track_slug: str | None, limit: int
) -> Sequence[tuple[QuickfireCard, Track]]:
    """Random cards from published tracks (one track, or all of them)."""
    stmt = (
        select(QuickfireCard, Track)
        .join(Track, Track.id == QuickfireCard.track_id)
        .where(Track.status == TrackStatus.PUBLISHED)
        .order_by(func.random())
        .limit(limit)
    )
    if track_slug:
        stmt = stmt.where(Track.slug == track_slug)
    return (await session.execute(stmt)).tuples().all()


async def calibration_deck(session: AsyncSession) -> list[tuple[QuickfireCard, Track]]:
    """One card per published track, in track order: a random 'core' card where there is one."""
    ranked = (
        select(
            QuickfireCard.id,
            func.row_number()
            .over(
                partition_by=QuickfireCard.track_id,
                # Cards near an even rating first (core cards start at 1500), then at random.
                order_by=(func.abs(QuickfireCard.rating - 1500.0) > 100, func.random()),
            )
            .label("n"),
        )
        .join(Track, Track.id == QuickfireCard.track_id)
        .where(Track.status == TrackStatus.PUBLISHED)
        .subquery()
    )
    rows = await session.execute(
        select(QuickfireCard, Track)
        .join(Track, Track.id == QuickfireCard.track_id)
        .join(ranked, ranked.c.id == QuickfireCard.id)
        .where(ranked.c.n == 1)
        .order_by(Track.position)
    )
    return list(rows.tuples().all())


async def cards_by_id(
    session: AsyncSession, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, tuple[QuickfireCard, Track]]:
    rows = await session.execute(
        select(QuickfireCard, Track)
        .join(Track, Track.id == QuickfireCard.track_id)
        .where(QuickfireCard.id.in_(ids), Track.status == TrackStatus.PUBLISHED)
    )
    return {card.id: (card, track) for card, track in rows.tuples().all()}


async def published_tracks(session: AsyncSession) -> list[Track]:
    rows = await session.scalars(
        select(Track).where(Track.status == TrackStatus.PUBLISHED).order_by(Track.position)
    )
    return list(rows.all())


async def seed_ratings(
    session: AsyncSession, user_id: uuid.UUID, ratings: dict[uuid.UUID, Rating]
) -> list[uuid.UUID]:
    """Insert starting ratings for tracks without one; return the tracks that got one."""
    if not ratings:
        return []
    stmt = (
        insert(SkillRating)
        .values(
            [
                {"user_id": user_id, "track_id": tid, "rating": r.rating, "rd": r.rd, "vol": r.vol}
                for tid, r in ratings.items()
            ]
        )
        .on_conflict_do_nothing(index_elements=["user_id", "track_id"])
        .returning(SkillRating.track_id)
    )
    return list((await session.scalars(stmt)).all())


# ---------------------------------------------------------------------------- runs (ADR 026)


def owned_by(owner: Owner) -> Any:
    """Runs belonging to a signed-in player, or to a guest token that never signed in."""
    if owner.user_id is not None:
        return QuickfireRun.user_id == owner.user_id
    return and_(QuickfireRun.guest_hash == owner.guest_hash, QuickfireRun.user_id.is_(None))


async def get_run(
    session: AsyncSession, run_id: uuid.UUID, *, lock: bool = False
) -> QuickfireRun | None:
    return await session.get(QuickfireRun, run_id, with_for_update=lock or None)


async def open_runs(session: AsyncSession, owner: Owner) -> list[QuickfireRun]:
    """The owner's runs not finished yet (normally at most one), locked for the caller."""
    rows = await session.scalars(
        select(QuickfireRun)
        .where(owned_by(owner), QuickfireRun.finished_at.is_(None))
        .order_by(QuickfireRun.started_at)
        .with_for_update()
    )
    return list(rows.all())


async def next_card(
    session: AsyncSession,
    run: QuickfireRun,
    owner: Owner,
    *,
    target: float,
    now: datetime,
) -> tuple[QuickfireCard, Track] | None:
    """A card for this run near `target` difficulty: never one already in the run, and one the
    owner hasn't seen in the last week while any remain. Some randomness, so runs differ."""
    in_run = select(QuickfireRunCard.card_id).where(QuickfireRunCard.run_id == run.id)
    seen = (
        select(QuickfireRunCard.card_id)
        .join(QuickfireRun, QuickfireRun.id == QuickfireRunCard.run_id)
        .where(owned_by(owner), QuickfireRunCard.served_at > now - qf.RECENT)
    )
    base = (
        select(QuickfireCard, Track)
        .join(Track, Track.id == QuickfireCard.track_id)
        .where(Track.status == TrackStatus.PUBLISHED, QuickfireCard.id.not_in(in_run))
        .order_by(func.abs(QuickfireCard.rating - target) + func.random() * 150)
        .limit(1)
    )
    if run.track_id is not None:
        base = base.where(QuickfireCard.track_id == run.track_id)
    for stmt in (base.where(QuickfireCard.id.not_in(seen)), base):
        found = (await session.execute(stmt)).first()
        if found is not None:
            return found[0], found[1]
    return None


async def serve(
    session: AsyncSession, run: QuickfireRun, card: QuickfireCard, position: int
) -> QuickfireRunCard:
    row = QuickfireRunCard(run_id=run.id, position=position, card_id=card.id)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


async def run_cards(
    session: AsyncSession, run_id: uuid.UUID
) -> list[tuple[QuickfireRunCard, QuickfireCard, Track]]:
    rows = await session.execute(
        select(QuickfireRunCard, QuickfireCard, Track)
        .join(QuickfireCard, QuickfireCard.id == QuickfireRunCard.card_id)
        .join(Track, Track.id == QuickfireCard.track_id)
        .where(QuickfireRunCard.run_id == run_id)
        .order_by(QuickfireRunCard.position)
    )
    return [(rc, card, track) for rc, card, track in rows.all()]


async def player_rating(session: AsyncSession, user_id: uuid.UUID) -> QuickfireRating | None:
    return await session.get(QuickfireRating, user_id)


async def finish(session: AsyncSession, run: QuickfireRun, reason: str, now: datetime) -> None:
    """End the run (the caller holds its row lock). Signed-in runs move the player's rating and
    each answered card's, once; guests' runs change no rating, the cards' included."""
    run.finished_at = now
    run.end_reason = reason
    if run.user_id is None:
        await session.flush()
        return
    answered = [
        (rc, card) for rc, card, _ in await run_cards(session, run.id) if rc.correct is not None
    ]
    await session.execute(
        insert(QuickfireRating).values(user_id=run.user_id).on_conflict_do_nothing()
    )
    mine = await session.get(
        QuickfireRating, run.user_id, with_for_update=True, populate_existing=True
    )
    assert mine is not None
    if run.length == "3m":
        mine.best_3m = max(mine.best_3m, run.points)
    else:
        mine.best_5m = max(mine.best_5m, run.points)
    mine.runs += 1
    if answered:
        before = Rating(mine.rating, mine.rd, mine.vol)
        change = qf.rate_run(
            before, [(Rating(c.rating, c.rd, c.vol), bool(rc.correct)) for rc, c in answered]
        )
        after = change.player_after
        mine.rating, mine.rd, mine.vol = after.rating, after.rd, after.vol
        for (_, card), new in zip(answered, change.cards_after, strict=True):
            card.rating, card.rd, card.vol = new.rating, new.rd, new.vol
        run.rating_before = as_dict(before)
        run.rating_after = as_dict(after)
    await session.flush()


async def recent_runs(
    session: AsyncSession, user_id: uuid.UUID, limit: int = 10
) -> list[tuple[QuickfireRun, str | None]]:
    """The player's finished runs, newest first, with the track's title (None: every track)."""
    rows = await session.execute(
        select(QuickfireRun, Track.title)
        .outerjoin(Track, Track.id == QuickfireRun.track_id)
        .where(QuickfireRun.user_id == user_id, QuickfireRun.finished_at.is_not(None))
        .order_by(QuickfireRun.started_at.desc())
        .limit(limit)
    )
    return [(run, title) for run, title in rows.all()]


async def card_in_open_run(session: AsyncSession, card_id: uuid.UUID, now: datetime) -> bool:
    """Whether some run is waiting on an answer to this card right now."""
    found = await session.scalar(
        select(QuickfireRunCard.run_id)
        .join(QuickfireRun, QuickfireRun.id == QuickfireRunCard.run_id)
        .where(
            QuickfireRunCard.card_id == card_id,
            QuickfireRunCard.answered_at.is_(None),
            QuickfireRun.finished_at.is_(None),
            QuickfireRun.ends_at > now - qf.GRACE,
        )
        .limit(1)
    )
    return found is not None
