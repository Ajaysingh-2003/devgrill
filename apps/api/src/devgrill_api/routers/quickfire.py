"""Quick Fire (no sandbox: free and unlimited for everyone, ADR 013): server-timed runs with a
rating of their own (ADR 026), and the onboarding calibration.

A run is 3 or 5 minutes and ends at the third wrong answer. The server owns the clock and the
deck: a run serves one card at a time (never its answer), checks each answer as it arrives,
and picks the next card near the player's level. A run nobody comes back to is finished the
next time its owner starts or opens one, so leaving never dodges a rating loss.

Onboarding records the player's experience and turns up to one calibration card per track
into starting ratings (devgrill.domain.calibration).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select

from devgrill.domain import calibration
from devgrill.domain import quickfire as qf
from devgrill.domain.enums import TrackStatus
from devgrill.domain.streaks import DEFAULT_TIMEZONE, activity_day
from devgrill.infra.models import QuickfireCard, QuickfireRun, Track
from devgrill.infra.repositories import attempts as attempt_repo
from devgrill.infra.repositories import profiles, progress
from devgrill.infra.repositories import quickfire as repo
from devgrill_api.deps import CurrentUser, GuestJti, OptionalUser, SessionDep, User
from devgrill_api.errors import AppError
from devgrill_api.ratelimit import rate_limit
from devgrill_api.routers.attempts import _owner
from devgrill_api.routers.me import _me
from devgrill_api.schemas import (
    OnboardingIn,
    OnboardingOut,
    QuickfireAnswerIn,
    QuickfireAnswerOut,
    QuickfireCardOut,
    QuickfireDeck,
    QuickfireMissOut,
    QuickfireOptionOut,
    QuickfireRecentOut,
    QuickfireRunAnswerIn,
    QuickfireRunAnswerOut,
    QuickfireRunIn,
    QuickfireRunOut,
    QuickfireServedOut,
    QuickfireShareOut,
    QuickfireStatsOut,
    QuickfireSummaryOut,
)

router = APIRouter(tags=["quickfire"])


def _card(card: QuickfireCard, track: Track) -> QuickfireCardOut:
    return QuickfireCardOut(
        id=card.id,
        track_slug=track.slug,
        track_title=track.title,
        kind=card.kind,
        prompt=str(card.prompt["text"]),
        evidence=[str(line) for line in card.prompt.get("evidence", [])],
        options=[QuickfireOptionOut(key=o["key"], text=o["text"]) for o in card.options],
    )


def _result(card: QuickfireCard, choice: str) -> QuickfireAnswerOut:
    return QuickfireAnswerOut(
        card_id=card.id,
        correct=choice == card.answer,
        answer=card.answer,
        explanation_md=card.explanation_md,
    )


def _option_text(card: QuickfireCard, key: str | None) -> str:
    return next((str(o["text"]) for o in card.options if o["key"] == key), "")


async def _streak_day(session: Any, user: CurrentUser) -> None:
    """Any Quick Fire play counts as the day's activity for the streak (PLAN §8.5)."""
    tz = str(user.profile.prefs.get("timezone") or DEFAULT_TIMEZONE)
    await progress.record_activity(
        session, user.id, activity_day(datetime.now(UTC), tz), "quickfire"
    )


# ---------------------------------------------------------------------------- runs


def _tally(run: QuickfireRun) -> qf.Tally:
    return qf.Tally(run.right, run.wrong, run.streak, run.best_streak, run.points)


async def _owned_run(
    session: Any, run_id: uuid.UUID, owner: attempt_repo.Owner, *, lock: bool = False
) -> QuickfireRun:
    run = await repo.get_run(session, run_id, lock=lock)
    mine = run is not None and (
        run.user_id == owner.user_id
        if owner.user_id is not None
        else run.user_id is None and run.guest_hash == owner.guest_hash
    )
    if run is None or not mine:
        raise AppError(404, "run_not_found", "There's no such run.")
    return run


async def _finish_if_over(session: Any, run: QuickfireRun, now: datetime) -> None:
    if run.finished_at is None:
        reason = qf.end_reason(_tally(run), now, run.ends_at)
        if reason is not None:
            await repo.finish(session, run, reason, now)


async def _summary(session: Any, run: QuickfireRun, cards: list[Any]) -> QuickfireSummaryOut:
    best_before = None
    if run.user_id is not None:
        best_before = await session.scalar(
            select(func.max(QuickfireRun.points)).where(
                QuickfireRun.user_id == run.user_id,
                QuickfireRun.length == run.length,
                QuickfireRun.finished_at.is_not(None),
                QuickfireRun.started_at < run.started_at,
            )
        )
    answered = [(rc, card, track) for rc, card, track in cards if rc.correct is not None]
    return QuickfireSummaryOut(
        answered=len(answered),
        right=run.right,
        points=run.points,
        best_streak=run.best_streak,
        end_reason=run.end_reason or "time",  # type: ignore[arg-type]
        rating_before=round(run.rating_before["rating"]) if run.rating_before else None,
        rating_after=round(run.rating_after["rating"]) if run.rating_after else None,
        best_before=best_before,
        personal_best=run.user_id is not None
        and run.points > 0
        and (best_before is None or run.points > best_before),
        missed=[
            QuickfireMissOut(
                track_title=track.title,
                prompt=str(card.prompt["text"]),
                evidence=[str(line) for line in card.prompt.get("evidence", [])],
                picked=_option_text(card, rc.choice),
                answer=_option_text(card, card.answer),
                explanation_md=card.explanation_md,
            )
            for rc, card, track in answered
            if not rc.correct
        ],
    )


async def _run_out(session: Any, run: QuickfireRun, now: datetime) -> QuickfireRunOut:
    cards = await repo.run_cards(session, run.id)
    track = await session.get(Track, run.track_id) if run.track_id else None
    current = None
    if run.finished_at is None and cards and cards[-1][0].answered_at is None:
        rc, card, card_track = cards[-1]
        current = QuickfireServedOut(position=rc.position, card=_card(card, card_track))
    return QuickfireRunOut(
        id=run.id,
        length=run.length,  # type: ignore[arg-type]
        track_slug=track.slug if track else None,
        track_title=track.title if track else None,
        started_at=run.started_at,
        ends_at=run.ends_at,
        server_now=now,
        right=run.right,
        wrong=run.wrong,
        strikes_left=_tally(run).strikes_left,
        streak=run.streak,
        points=run.points,
        current=current,
        finished=run.finished_at is not None,
        summary=await _summary(session, run, cards) if run.finished_at is not None else None,
    )


async def _target(session: Any, run: QuickfireRun) -> float:
    rating = await repo.player_rating(session, run.user_id) if run.user_id else None
    return qf.target_rating(rating.rating if rating else 1500.0, _tally(run))


@router.post(
    "/quickfire/runs",
    response_model=QuickfireRunOut,
    status_code=201,
    dependencies=[Depends(rate_limit("quickfire-run", limit=30, window_s=600))],
)
async def start_run(
    body: QuickfireRunIn, session: SessionDep, user: OptionalUser, jti: GuestJti
) -> QuickfireRunOut:
    """Start a run (signed in, or with a guest token): the clock starts now, and the first card
    comes back. A run still open is finished first ("replaced" if its time hadn't run out)."""
    owner = _owner(user, jti)
    now = datetime.now(UTC)
    for old in await repo.open_runs(session, owner):
        reason = qf.end_reason(_tally(old), now, old.ends_at) or "replaced"
        await repo.finish(session, old, reason, now)

    track_id = None
    if body.track is not None:
        track = await session.scalar(
            select(Track).where(Track.slug == body.track, Track.status == TrackStatus.PUBLISHED)
        )
        if track is None:
            raise AppError(404, "track_not_found", "There's no such track.")
        track_id = track.id
    run = QuickfireRun(
        user_id=owner.user_id,
        guest_hash=owner.guest_hash,
        length=body.length,
        track_id=track_id,
        started_at=now,
        ends_at=qf.ends_at(now, body.length),
    )
    session.add(run)
    await session.flush()
    first = await repo.next_card(session, run, owner, target=await _target(session, run), now=now)
    if first is None:
        raise AppError(409, "no_cards", "There are no cards to play yet.")
    await repo.serve(session, run, first[0], 0)
    if user is not None:
        await _streak_day(session, user)
    await session.refresh(run)
    return await _run_out(session, run, now)


@router.get("/quickfire/runs/{run_id}", response_model=QuickfireRunOut)
async def get_run(
    run_id: uuid.UUID, session: SessionDep, response: Response, user: OptionalUser, jti: GuestJti
) -> QuickfireRunOut:
    """A run as it stands: the card to answer, or the results once it's over (a refresh
    resumes it; the clock kept running)."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    run = await _owned_run(session, run_id, _owner(user, jti), lock=True)
    await _finish_if_over(session, run, now)
    return await _run_out(session, run, now)


@router.post(
    "/quickfire/runs/{run_id}/answers",
    response_model=QuickfireRunAnswerOut,
    dependencies=[Depends(rate_limit("quickfire-answer", limit=120, window_s=60))],
)
async def answer_in_run(
    run_id: uuid.UUID,
    body: QuickfireRunAnswerIn,
    session: SessionDep,
    user: OptionalUser,
    jti: GuestJti,
) -> QuickfireRunAnswerOut:
    """Answer the card at `position`. Comes back with whether it was right and why, the points
    it earned, and the run: the next card, or the results. Sending the same answer again (a
    retry) returns the same result; an answer after the clock runs out is a 409 `run_over`."""
    now = datetime.now(UTC)
    owner = _owner(user, jti)
    run = await _owned_run(session, run_id, owner, lock=True)
    cards = await repo.run_cards(session, run.id)
    served = next(((rc, c) for rc, c, _ in cards if rc.position == body.position), None)
    if served is None:
        raise AppError(409, "stale_card", "That card isn't the one in play. Reload the run.")
    rc, card = served
    if rc.answered_at is not None:  # a retry of an answer that already counted
        if rc.choice != body.choice:
            raise AppError(409, "already_answered", "That card has been answered.")
        return QuickfireRunAnswerOut(
            result=_result(card, body.choice),
            earned=rc.points,
            run=await _run_out(session, run, now),
        )
    if run.finished_at is not None or not qf.accepts(now, run.ends_at):
        await _finish_if_over(session, run, now)
        await session.commit()  # the finish stands; the error below would roll it back
        raise AppError(409, "run_over", "Time's up: that answer came after the clock ran out.")

    correct = body.choice == card.answer
    seconds = (now - rc.served_at).total_seconds()
    tally, earned = qf.score(_tally(run), correct, seconds)
    rc.answered_at, rc.choice, rc.correct, rc.points = now, body.choice, correct, earned
    run.right, run.wrong, run.streak = tally.right, tally.wrong, tally.streak
    run.best_streak, run.points = tally.best_streak, tally.points
    await session.flush()

    reason = qf.end_reason(tally, now, run.ends_at)
    if reason is None:
        nxt = await repo.next_card(session, run, owner, target=await _target(session, run), now=now)
        if nxt is None:
            reason = "deck"
        else:
            await repo.serve(session, run, nxt[0], rc.position + 1)
    if reason is not None:
        await repo.finish(session, run, reason, now)
    return QuickfireRunAnswerOut(
        result=_result(card, body.choice), earned=earned, run=await _run_out(session, run, now)
    )


@router.get("/me/quickfire", response_model=QuickfireStatsOut, tags=["me"])
async def my_quickfire(user: User, session: SessionDep, response: Response) -> QuickfireStatsOut:
    """The player's Quick Fire rating (None before their first finished run), bests and recent
    runs. Any run left open is finished first, so the numbers are current."""
    response.headers["Cache-Control"] = "no-store"
    now = datetime.now(UTC)
    for run in await repo.open_runs(session, attempt_repo.Owner(user_id=user.id)):
        await _finish_if_over(session, run, now)
    mine = await repo.player_rating(session, user.id)
    return QuickfireStatsOut(
        rating=round(mine.rating) if mine and mine.runs else None,
        rd=round(mine.rd) if mine and mine.runs else None,
        runs=mine.runs if mine else 0,
        best_3m=mine.best_3m if mine else 0,
        best_5m=mine.best_5m if mine else 0,
        recent=[
            QuickfireRecentOut(
                id=run.id,
                length=run.length,  # type: ignore[arg-type]
                track_title=title,
                right=run.right,
                points=run.points,
                finished_at=run.finished_at,  # type: ignore[arg-type]
            )
            for run, title in await repo.recent_runs(session, user.id)
        ],
    )


@router.get("/share/quickfire/{run_id}", response_model=QuickfireShareOut, tags=["share"])
async def share_quickfire(
    run_id: uuid.UUID, session: SessionDep, response: Response
) -> QuickfireShareOut:
    """A finished run's score for its share card: public to anyone with the link (the run id
    is unguessable). Nothing about who played or which cards came up."""
    run = await repo.get_run(session, run_id)
    if run is None or run.finished_at is None:
        raise AppError(404, "share_not_found", "There is no result to share at this link.")
    track = await session.get(Track, run.track_id) if run.track_id else None
    response.headers["Cache-Control"] = "public, max-age=86400"  # a finished run never changes
    return QuickfireShareOut(
        length=run.length,  # type: ignore[arg-type]
        track_title=track.title if track else None,
        right=run.right,
        points=run.points,
        best_streak=run.best_streak,
        played_on=activity_day(run.started_at),
    )


# ---------------------------------------------------------------------------- onboarding


@router.post(
    "/quickfire/cards/{card_id}/answer",
    response_model=QuickfireAnswerOut,
    dependencies=[Depends(rate_limit("quickfire-answer", limit=120, window_s=60))],
)
async def answer_card(
    card_id: uuid.UUID, body: QuickfireAnswerIn, session: SessionDep, user: User
) -> QuickfireAnswerOut:
    """Check one card outside a run (the onboarding calibration), with the answer and why.

    It reveals the answer, so it refuses while any run is waiting on that card: otherwise it
    would answer a run's card for you."""
    found = (await repo.cards_by_id(session, [card_id])).get(card_id)
    if found is None:
        raise AppError(404, "card_not_found", "There's no such card.")
    if await repo.card_in_open_run(session, card_id, datetime.now(UTC)):
        raise AppError(409, "card_in_run", "That card is in a run being played. Answer it there.")
    await _streak_day(session, user)
    return _result(found[0], body.choice)


@router.get("/onboarding/calibration", response_model=QuickfireDeck)
async def calibration_deck(user: User, session: SessionDep, response: Response) -> QuickfireDeck:
    """One card per track for the optional calibration (skippable)."""
    response.headers["Cache-Control"] = "no-store"
    return QuickfireDeck(cards=[_card(c, t) for c, t in await repo.calibration_deck(session)])


@router.post(
    "/me/onboarding",
    response_model=OnboardingOut,
    dependencies=[Depends(rate_limit("onboarding", limit=10, window_s=3600))],
)
async def finish_onboarding(body: OnboardingIn, user: User, session: SessionDep) -> OnboardingOut:
    """Save experience and role, check the calibration answers, seed starting ratings."""
    found = await repo.cards_by_id(session, [a.card_id for a in body.answers])
    results = []
    by_track: dict[str, bool] = {}
    for a in body.answers:
        if a.card_id not in found:
            raise AppError(400, "card_not_found", "One of the answered cards doesn't exist.")
        card, track = found[a.card_id]
        result = _result(card, a.choice)
        results.append(result)
        by_track.setdefault(track.slug, result.correct)  # the first card per track counts

    tracks = await repo.published_tracks(session)
    starting = calibration.starting_ratings(
        body.experience_level, [t.slug for t in tracks], by_track
    )
    ids = {t.slug: t.id for t in tracks}
    seeded = await repo.seed_ratings(
        session, user.id, {ids[slug]: r for slug, r in starting.items()}
    )

    profile = user.profile
    profile.experience_level = body.experience_level
    profile.prefs = profiles.merged_prefs(
        profile.prefs, {"onboarded": True, "job_role": body.job_role}
    )
    await session.flush()
    await session.refresh(profile)
    return OnboardingOut(
        me=_me(profile),
        results=results,
        seeded_tracks=[t.slug for t in tracks if t.id in set(seeded)],
    )
