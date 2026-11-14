"""Real outages (9D, ADR 027): when a player meets the next one, and which one.

A real outage is a drill rebuilt from a real company's public outage write-up. It isn't listed
anywhere; each player meets it as a modal on a day they can't predict:

- **First one:** once the player has finished a drill and has had their account for 3 days, a
  random 0 to 3 days later.
- **Afterwards:** a random 3 to 10 days after the last one was shown, while they have unsolved
  ones. Closing the modal is fine: it comes back on another random day, never the same day.
- **Which one:** the oldest one they've never been shown, else the one shown longest ago. A
  solved outage is never shown again.
- **New ones:** when a new one is published, everyone's next day is pulled to within 7 days,
  so it reaches players spread over a week rather than all at once.

Pure rules: the API keeps the state (infra.models.outages).
"""

from __future__ import annotations

import random
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

#: A new account waits this long before its first real outage, and must have finished a drill.
FIRST_WAIT: Final = timedelta(days=3)
#: The first one is due a random 0 to 3 days after a player becomes eligible.
FIRST_SPREAD_DAYS: Final = (0, 3)
#: Later ones come a random 3 to 10 days after the last showing.
GAP_DAYS: Final = (3, 10)
#: A newly published outage reaches every player within this many days.
PUBLISH_WINDOW_DAYS: Final = 7


def eligible(*, signed_up_on: date, today: date, finished_drills: int) -> bool:
    """Whether a player is ready for real outages at all (onboarding is never interrupted)."""
    return finished_drills > 0 and today - signed_up_on >= FIRST_WAIT


def first_due(today: date, rng: random.Random) -> date:
    return today + timedelta(days=rng.randint(*FIRST_SPREAD_DAYS))


def next_due(today: date, rng: random.Random) -> date:
    return today + timedelta(days=rng.randint(*GAP_DAYS))


def due(today: date, next_on: date, last_shown_on: date | None) -> bool:
    """Whether today is a day to show one: the day has come, and none was shown today."""
    return next_on <= today and last_shown_on != today


@dataclass(frozen=True, slots=True)
class Candidate:
    scenario_id: uuid.UUID
    published_at: datetime
    #: When this player last saw it (None: never).
    last_shown_at: datetime | None
    solved: bool


def pick(candidates: Sequence[Candidate]) -> uuid.UUID | None:
    """The outage to show: never-shown ones first, oldest published first; then the one shown
    longest ago. Solved ones never come back."""
    open_ = [c for c in candidates if not c.solved]
    if not open_:
        return None
    fresh = sorted((c for c in open_ if c.last_shown_at is None), key=lambda c: c.published_at)
    if fresh:
        return fresh[0].scenario_id
    return min(open_, key=lambda c: c.last_shown_at or c.published_at).scenario_id


def name(company: str, anonymous_name: str, *, anonymized: bool) -> str:
    """Who the outage happened to, as shown (a takedown shows the anonymous name)."""
    return anonymous_name if anonymized else company


def disclaimer(company: str, *, anonymized: bool) -> str:
    """Every modal and reveal says the drill is ours, not theirs (docs/plans/9d §3)."""
    if anonymized:
        return "Based on a company's public write-up of a real outage."
    return f"Based on {company}'s public write-up. Not affiliated with or endorsed by {company}."
