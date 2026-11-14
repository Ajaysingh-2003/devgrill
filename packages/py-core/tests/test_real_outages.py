"""Real outages (9D, ADR 027): who is ready, when one is due, which one, and the wording rules."""

from __future__ import annotations

import random
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from devgrill.domain import real_outages as rules
from devgrill.domain.real_outages import Candidate
from devgrill.domain.spec import RealOutageSpec, ScenarioSpec

TODAY = date(2026, 11, 14)


def test_new_players_wait_for_a_finished_drill_and_three_days() -> None:
    joined = TODAY - timedelta(days=3)
    assert rules.eligible(signed_up_on=joined, today=TODAY, finished_drills=1)
    assert not rules.eligible(signed_up_on=joined, today=TODAY, finished_drills=0)
    assert not rules.eligible(
        signed_up_on=TODAY - timedelta(days=2), today=TODAY, finished_drills=5
    )


def test_due_days_are_random_within_their_window() -> None:
    rng = random.Random(7)
    firsts = {rules.first_due(TODAY, rng) - TODAY for _ in range(200)}
    gaps = {rules.next_due(TODAY, rng) - TODAY for _ in range(400)}
    assert firsts == {timedelta(days=d) for d in range(0, 4)}
    assert gaps == {timedelta(days=d) for d in range(3, 11)}


def test_never_twice_on_the_same_day() -> None:
    assert rules.due(TODAY, TODAY, None)
    assert rules.due(TODAY, TODAY - timedelta(days=2), TODAY - timedelta(days=5))
    assert not rules.due(TODAY, TODAY + timedelta(days=1), None)
    # Shown today and closed: it comes back another day, never the same one.
    assert not rules.due(TODAY, TODAY, TODAY)


def _c(published_day: int, shown_day: int | None = None, *, solved: bool = False) -> Candidate:
    def at(d: int) -> datetime:
        return datetime(2026, 1, d, tzinfo=UTC)

    return Candidate(uuid.uuid4(), at(published_day), at(shown_day) if shown_day else None, solved)


def test_never_shown_first_oldest_first_then_the_longest_ago_and_never_solved_ones() -> None:
    old, new = _c(1), _c(5)
    assert rules.pick([new, old]) == old.scenario_id
    seen_long_ago, seen_lately = _c(1, shown_day=2), _c(2, shown_day=9)
    assert rules.pick([seen_lately, seen_long_ago, new]) == new.scenario_id
    assert rules.pick([seen_lately, seen_long_ago]) == seen_long_ago.scenario_id
    assert rules.pick([_c(1, solved=True), _c(2, 3, solved=True)]) is None
    assert rules.pick([]) is None


def test_the_name_and_the_disclaimer_follow_a_takedown() -> None:
    assert rules.name("Cloudflare", "A large CDN", anonymized=False) == "Cloudflare"
    assert rules.name("Cloudflare", "A large CDN", anonymized=True) == "A large CDN"
    assert "Not affiliated with or endorsed by Cloudflare" in rules.disclaimer(
        "Cloudflare", anonymized=False
    )
    assert "Cloudflare" not in rules.disclaimer("Cloudflare", anonymized=True)


def _outage(**changes: Any) -> dict[str, Any]:
    return {
        "company": "Example Co",
        "anonymous_name": "A company",
        "occurred_on": "2020-01-01",
        "symptom": "Every page returned errors for half an hour.",
        "retelling": "x" * 220,
        "timeline": ["10:00 UTC: a", "10:05 UTC: b", "10:30 UTC: c"],
        "they_changed": "They changed the rollout process.",
        "sources": [{"title": "The write-up", "url": "https://example.com/postmortem"}],
        **changes,
    }


def test_sources_must_be_https() -> None:
    RealOutageSpec.model_validate(_outage())
    with pytest.raises(ValidationError):
        RealOutageSpec.model_validate(
            _outage(sources=[{"title": "The write-up", "url": "http://example.com/x"}])
        )


def test_a_real_outage_is_pro_and_out_of_the_daily() -> None:
    base: dict[str, Any] = {
        "slug": "x",
        "title": "X",
        "track": "memory",
        "difficulty": "sev1",
        "est_minutes": 30,
        "summary": "s",
        "base_app": "shopkart",
        "briefing": {"story": "s", "system": [], "goals": []},
        "real_outage": _outage(),
    }
    with pytest.raises(ValidationError, match="out of the Daily"):
        ScenarioSpec.model_validate(base)
    with pytest.raises(ValidationError, match="Pro drill"):
        ScenarioSpec.model_validate({**base, "daily": False, "access": "free"})
    assert ScenarioSpec.model_validate({**base, "daily": False}).real_outage is not None
