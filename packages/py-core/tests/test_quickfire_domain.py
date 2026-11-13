"""Quick Fire run rules (ADR 026): the clock, points, strikes, difficulty and the run's rating."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from devgrill.domain import quickfire as qf
from devgrill.domain.glicko2 import Rating

T0 = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)


def test_the_server_clock_has_a_short_grace() -> None:
    end = qf.ends_at(T0, "3m")
    assert end == T0 + timedelta(minutes=3)
    assert qf.ends_at(T0, "5m") == T0 + timedelta(minutes=5)
    assert qf.accepts(end + timedelta(seconds=2), end)
    assert not qf.accepts(end + timedelta(seconds=4), end)


@pytest.mark.parametrize(("seconds", "bonus"), [(0, 50), (5, 50), (12.5, 25), (20, 0), (90, 0)])
def test_quick_answers_earn_more(seconds: float, bonus: int) -> None:
    assert qf.speed_bonus(seconds) == bonus


def test_points_for_right_answers_in_a_row() -> None:
    tally = qf.Tally()
    earned = []
    for _ in range(8):
        tally, points = qf.score(tally, True, 30.0)  # slow: no speed bonus
        earned.append(points)
    # +10 per answer in a row after the second, capped at +50.
    assert earned == [100, 100, 110, 120, 130, 140, 150, 150]
    assert (tally.right, tally.streak, tally.best_streak) == (8, 8, 8)


def test_a_wrong_answer_is_a_strike_and_resets_the_streak() -> None:
    tally, _ = qf.score(qf.Tally(), True, 1.0)
    tally, _ = qf.score(tally, True, 1.0)
    tally, earned = qf.score(tally, False, 1.0)
    assert earned == 0
    assert (tally.wrong, tally.streak, tally.best_streak, tally.strikes_left) == (1, 0, 2, 2)
    assert tally.points == 300  # two quick right answers: 150 each


def test_a_run_ends_at_three_strikes_or_when_time_is_up() -> None:
    end = qf.ends_at(T0, "3m")
    assert qf.end_reason(qf.Tally(wrong=2), T0, end) is None
    assert qf.end_reason(qf.Tally(wrong=3), T0, end) == "strikes"
    assert qf.end_reason(qf.Tally(), end + timedelta(seconds=10), end) == "time"


def test_the_next_card_follows_how_the_run_goes() -> None:
    assert qf.target_rating(1500, qf.Tally()) == 1500
    assert qf.target_rating(1500, qf.Tally(right=3)) == 1620
    assert qf.target_rating(1500, qf.Tally(right=1, wrong=2)) == 1460
    assert qf.target_rating(1500, qf.Tally(right=30)) == 1800  # bounded


def test_a_good_run_raises_the_rating_and_hard_cards_lose_to_it() -> None:
    player = Rating(1500, 200, 0.06)
    cards = [Rating(1600, 120, 0.06)] * 6
    change = qf.rate_run(player, [(c, True) for c in cards])
    assert 0 < change.delta <= qf.MAX_RUN_DELTA
    assert all(after.rating < 1600 for after in change.cards_after)
    assert all(1600 - after.rating <= qf.MAX_CARD_DELTA for after in change.cards_after)


def test_a_bad_run_lowers_it_but_never_by_more_than_the_cap() -> None:
    new_player = Rating(1500, 350, 0.06)
    change = qf.rate_run(new_player, [(Rating(1300, 50, 0.06), False)] * 12)
    assert change.delta == -qf.MAX_RUN_DELTA
