"""Real outages (9D, ADR 027): hidden from every list, met as a modal on a due day, Pro to play,
and revealed on the debrief once the run is over."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.domain.enums import AttemptMode, AttemptState, Plan
from devgrill.infra.models import (
    Attempt,
    Entitlement,
    OutageDelivery,
    OutageSchedule,
    Profile,
    Scenario,
)

pytestmark = pytest.mark.integration

OUTAGE = "502s-everywhere"
# The others (Facebook 2010, GitLab 2017, Knight Capital 2012), shown to test players this many
# days ago: the never-shown rule offers Cloudflare first whatever order the seed published them
# in, and the one shown longest ago comes next.
OTHERS = {"down-for-everyone": 60, "six-hours-missing": 50, "paid-over-and-over": 40}
OTHER = "down-for-everyone"


async def make_pro(session: AsyncSession, user: uuid.UUID) -> None:
    await session.execute(
        update(Entitlement).where(Entitlement.user_id == user).values(plan=Plan.PRO)
    )
    await session.commit()


async def past_attempts(session: AsyncSession, user: uuid.UUID, count: int) -> None:
    """Ended drills (expired ttl-zero runs), as finished play."""
    version = await session.scalar(
        select(Scenario.current_version_id).where(Scenario.slug == "ttl-zero")
    )
    now = datetime.now(UTC)
    for _ in range(count):
        session.add(
            Attempt(
                user_id=user,
                scenario_version_id=version,
                mode=AttemptMode.GUIDED,
                state=AttemptState.EXPIRED,
                started_at=now - timedelta(minutes=10),
                ended_at=now,
            )
        )
    await session.commit()


def _player(api: TestClient, auth, login: str) -> tuple[uuid.UUID, dict[str, str]]:  # type: ignore[no-untyped-def]
    user = uuid.uuid4()
    headers = auth(user, login=login)
    api.get("/v1/me", headers=headers)
    return user, headers


async def _ready(session: AsyncSession, user: uuid.UUID) -> None:
    """A player who joined four days ago and has finished a drill."""
    await session.execute(
        update(Profile)
        .where(Profile.user_id == user)
        .values(created_at=datetime.now(UTC) - timedelta(days=4))
    )
    await session.commit()
    await past_attempts(session, user, 1)
    for slug, days in OTHERS.items():
        await _seen_long_ago(session, user, slug, days)


async def _seen_long_ago(session: AsyncSession, user: uuid.UUID, slug: str, days: int) -> None:
    scenario = await session.scalar(select(Scenario.id).where(Scenario.slug == slug))
    when = datetime.now(UTC) - timedelta(days=days)
    session.add(
        OutageDelivery(user_id=user, scenario_id=scenario, first_shown_at=when, last_shown_at=when)
    )
    await session.commit()


async def _due_today(session: AsyncSession, user: uuid.UUID) -> None:
    await session.execute(
        update(OutageSchedule)
        .where(OutageSchedule.user_id == user)
        .values(next_on=text("current_date - 1"), last_shown_on=None)
    )
    await session.commit()


def _page(api: TestClient, headers: dict[str, str]):  # type: ignore[no-untyped-def]
    res = api.get("/v1/me/outage-page", headers=headers)
    assert res.status_code == 200, res.text
    return res.json()["outage"]


async def test_real_outages_are_never_listed(api: TestClient, seeded: AsyncSession, auth) -> None:  # type: ignore[no-untyped-def]
    flag = await seeded.scalar(select(Scenario.real_outage).where(Scenario.slug == OUTAGE))
    assert flag is True
    library = api.get("/v1/scenarios", params={"limit": 100}).json()["items"]
    assert OUTAGE not in {s["slug"] for s in library}
    assert api.get("/v1/scenarios", params={"q": "every page"}).json()["items"] == []
    memory = api.get("/v1/tracks/memory").json()
    assert OUTAGE not in {s["slug"] for s in memory.get("scenarios", [])}
    # Nobody can open it before it has been shown to them.
    _, headers = _player(api, auth, "no-outage-yet")
    assert api.get(f"/v1/scenarios/{OUTAGE}").status_code == 404
    assert api.get(f"/v1/scenarios/{OUTAGE}", headers=headers).status_code == 404
    assert api.get(f"/v1/scenarios/{OUTAGE}/play", headers=headers).status_code == 404
    start = api.post("/v1/attempts", json={"scenario_slug": OUTAGE}, headers=headers)
    assert start.status_code == 404
    case_files = api.get("/v1/case-files").json()["items"]
    assert OUTAGE not in {c["slug"] for c in case_files}


async def test_the_modal_waits_for_a_ready_player_and_a_due_day(
    api: TestClient, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    user, headers = _player(api, auth, "outage-free")
    assert api.get("/v1/me/outage-page").status_code == 401
    assert _page(api, headers) is None  # new, no finished drill: not yet
    await _ready(seeded, user)
    _page(api, headers)  # eligible: the first due day is set, 0 to 3 days out
    first = await seeded.scalar(
        select(OutageSchedule.next_on).where(OutageSchedule.user_id == user)
    )
    assert first is not None
    assert 0 <= (first - datetime.now(UTC).date()).days <= 4

    await _due_today(seeded, user)
    outage = _page(api, headers)
    assert outage["slug"] == OUTAGE and outage["name"] == "Cloudflare"
    assert outage["occurred_on"] == "2019-07-02"
    assert "502" in outage["symptom"] and "regex" not in outage["symptom"].lower()
    assert "Not affiliated with or endorsed by Cloudflare" in outage["disclaimer"]
    # Free plan: the same modal, with an upgrade link instead of a start.
    assert (outage["playable"], outage["upgrade"]) == (False, True)

    shown = api.post(f"/v1/me/outage-page/{OUTAGE}/shown", headers=headers)
    assert shown.status_code == 204
    assert _page(api, headers) is None  # never twice the same day
    later = await seeded.scalar(
        select(OutageSchedule.next_on).where(OutageSchedule.user_id == user)
    )
    assert later is not None
    assert 3 <= (later - datetime.now(UTC).date()).days <= 10

    # Shown: now the briefing opens, and starting it is the plan's call.
    briefing = api.get(f"/v1/scenarios/{OUTAGE}", headers=headers).json()
    assert briefing["real_outage"]["name"] == "Cloudflare"
    assert "retelling" not in briefing["real_outage"]
    check = api.get(f"/v1/scenarios/{OUTAGE}/play", headers=headers).json()
    assert (check["reason"], check["upgrade"]) == ("upgrade_required", True)


async def test_pro_plays_it_and_the_debrief_reveals_what_really_happened(
    api: TestClient, seeded: AsyncSession, auth, fakes
) -> None:  # type: ignore[no-untyped-def]
    user, headers = _player(api, auth, "outage-pro")
    await make_pro(seeded, user)
    await _ready(seeded, user)
    _page(api, headers)
    await _due_today(seeded, user)
    outage = _page(api, headers)
    assert (outage["playable"], outage["upgrade"]) == (True, False)
    api.post(f"/v1/me/outage-page/{OUTAGE}/shown", headers=headers)

    started = api.post("/v1/attempts", json={"scenario_slug": OUTAGE}, headers=headers)
    assert started.status_code == 202, started.text
    attempt_id = started.json()["id"]
    # The run ends (as the sandbox's TTL would) and the debrief tells the real story.
    await seeded.execute(
        update(Attempt)
        .where(Attempt.id == attempt_id)
        .values(
            state=AttemptState.RESOLVED, resolved_at=datetime.now(UTC), ended_at=datetime.now(UTC)
        )
    )
    await seeded.commit()
    debrief = api.get(f"/v1/attempts/{attempt_id}/debrief", headers=headers).json()
    reveal = debrief["real_outage"]
    assert reveal["name"] == "Cloudflare"
    assert "27 minutes" in reveal["retelling"]
    assert len(reveal["timeline"]) >= 3
    assert reveal["sources"][0]["url"].startswith("https://blog.cloudflare.com/")
    # Solved: it's in their collection, and never offered again.
    profile = api.get("/v1/users/outage-pro", headers=headers).json()
    assert [o["slug"] for o in profile["real_outages"]] == [OUTAGE]
    await _due_today(seeded, user)
    nxt = _page(api, headers)
    assert nxt["slug"] == OTHER and nxt["name"] == "Facebook"
    assert not {"cache", "config", "database"} & set(nxt["symptom"].lower().split())


async def test_the_console_can_open_any_real_outage(
    api: TestClient, seeded: AsyncSession, root_admin
) -> None:  # type: ignore[no-untyped-def]
    assert api.get(f"/v1/scenarios/{OUTAGE}", headers=root_admin()).status_code == 200


async def test_an_ended_attempt_on_another_drill_counts_as_finished(
    api: TestClient, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    """Only ended drills count; one still running doesn't make a player ready."""
    user, headers = _player(api, auth, "outage-running")
    await seeded.execute(
        update(Profile)
        .where(Profile.user_id == user)
        .values(created_at=datetime.now(UTC) - timedelta(days=10))
    )
    version = await seeded.scalar(
        select(Scenario.current_version_id).where(Scenario.slug == "ttl-zero")
    )
    seeded.add(
        Attempt(
            user_id=user,
            scenario_version_id=version,
            mode=AttemptMode.GUIDED,
            state=AttemptState.ACTIVE,
        )
    )
    await seeded.commit()
    assert _page(api, headers) is None
    assert (
        await seeded.scalar(select(OutageSchedule.user_id).where(OutageSchedule.user_id == user))
        is None
    )
