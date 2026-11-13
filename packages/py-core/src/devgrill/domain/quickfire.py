"""Quick Fire runs (PLAN Phase 9 task 1, ADR 026): the clock, points, strikes, which card comes
next, and the run's rating.

Pure rules; the API keeps the state. A run is 3 or 5 minutes and ends at the third wrong answer.
The server owns the clock: a run's `ends_at` is fixed when it starts, and an answer counts only
if it arrives by then (plus a short grace for the round trip).

Points reward a right answer (100), a quick one (up to +50) and a run of them (up to +50).
The rating is Glicko-2, like the drills', but its own number: a run is one rating period in
which the player plays each card they answered.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal

from devgrill.domain import glicko2
from devgrill.domain.glicko2 import Rating, Result

RunLength = Literal["3m", "5m"]
EndReason = Literal["time", "strikes", "deck", "replaced"]

RUN_SECONDS: Final[dict[RunLength, int]] = {"3m": 180, "5m": 300}
STRIKES: Final = 3
#: An answer sent as the clock hits zero still counts (the network round trip).
GRACE: Final = timedelta(seconds=3)

BASE_POINTS: Final = 100
#: Full speed bonus up to FAST_S after the card appeared, none from SLOW_S on.
SPEED_BONUS: Final = 50
FAST_S: Final = 5.0
SLOW_S: Final = 20.0
#: +10 for each right answer in a row after the second, at most +50.
STREAK_STEP: Final = 10
STREAK_CAP: Final = 50

#: How far each right (or wrong) answer moves the next card's difficulty, and the most it can.
STEP: Final = 40.0
MAX_SHIFT: Final = 300.0
#: Cards the player answered this recently are kept back while others remain.
RECENT: Final = timedelta(days=7)

#: The most one run moves the player's rating, and a card's.
MAX_RUN_DELTA: Final = 150.0
MAX_CARD_DELTA: Final = 60.0


def ends_at(started: datetime, length: RunLength) -> datetime:
    return started + timedelta(seconds=RUN_SECONDS[length])


def accepts(now: datetime, run_ends_at: datetime) -> bool:
    """Whether an answer arriving at `now` still counts."""
    return now <= run_ends_at + GRACE


@dataclass(frozen=True, slots=True)
class Tally:
    right: int = 0
    wrong: int = 0
    streak: int = 0
    best_streak: int = 0
    points: int = 0

    @property
    def strikes_left(self) -> int:
        return max(0, STRIKES - self.wrong)


def speed_bonus(seconds: float) -> int:
    if seconds <= FAST_S:
        return SPEED_BONUS
    if seconds >= SLOW_S:
        return 0
    return round(SPEED_BONUS * (SLOW_S - seconds) / (SLOW_S - FAST_S))


def score(tally: Tally, correct: bool, seconds: float) -> tuple[Tally, int]:
    """The tally after one answer, and the points that answer earned."""
    if not correct:
        return Tally(tally.right, tally.wrong + 1, 0, tally.best_streak, tally.points), 0
    streak = tally.streak + 1
    earned = (
        BASE_POINTS
        + speed_bonus(max(0.0, seconds))
        + min(STREAK_CAP, STREAK_STEP * max(0, streak - 2))
    )
    return (
        Tally(
            tally.right + 1,
            tally.wrong,
            streak,
            max(tally.best_streak, streak),
            tally.points + earned,
        ),
        earned,
    )


def end_reason(tally: Tally, now: datetime, run_ends_at: datetime) -> EndReason | None:
    """Why the run is over now, or None while it goes on (running out of cards is the caller's)."""
    if tally.wrong >= STRIKES:
        return "strikes"
    if not accepts(now, run_ends_at):
        return "time"
    return None


def target_rating(player: float, tally: Tally) -> float:
    """The difficulty to aim the next card at: the player's rating, nudged up by each right
    answer this run and down by each wrong one, so a run settles near what they can do."""
    shift = STEP * (tally.right - tally.wrong)
    return player + max(-MAX_SHIFT, min(MAX_SHIFT, shift))


# ---------------------------------------------------------------------------- rating


@dataclass(frozen=True, slots=True)
class RunRating:
    player_before: Rating
    player_after: Rating
    #: Each answered card's rating after the run, in the order given.
    cards_after: list[Rating]

    @property
    def delta(self) -> float:
        return self.player_after.rating - self.player_before.rating


def _bounded(before: Rating, after: Rating, limit: float) -> Rating:
    delta = max(-limit, min(limit, after.rating - before.rating))
    return Rating(before.rating + delta, after.rd, after.vol)


def rate_run(player: Rating, answers: list[tuple[Rating, bool]]) -> RunRating:
    """One rating period: the player against each answered card (right = 1, wrong = 0); each
    card against the player's rating before the run, with the opposite result."""
    games = [Result(card, 1.0 if correct else 0.0) for card, correct in answers]
    after = _bounded(player, glicko2.rate(player, games), MAX_RUN_DELTA)
    cards = [
        _bounded(
            card, glicko2.rate(card, [Result(player, 0.0 if correct else 1.0)]), MAX_CARD_DELTA
        )
        for card, correct in answers
    ]
    return RunRating(player, after, cards)
