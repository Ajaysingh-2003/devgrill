"""Phase 9A (ADR 025): the plans page data, a player's own plan and allowances, and the admin
grants that give Pro to founders, playtesters and cohorts until billing exists."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.domain import entitlements as policy
from devgrill.infra.models import AuditLog, Entitlement

pytestmark = pytest.mark.integration


def _player(api: TestClient, auth, login: str) -> tuple[uuid.UUID, dict[str, str]]:  # type: ignore[no-untyped-def]
    user = uuid.uuid4()
    headers = auth(user, login=login)
    assert api.get("/v1/me", headers=headers).status_code == 200  # creates the profile
    return user, headers


def _ist_today() -> str:
    return datetime.now(policy.IST).date().isoformat()


def test_the_plans_page_reads_the_enforced_limits(api: TestClient, seeded: AsyncSession) -> None:
    res = api.get("/v1/plans")
    assert res.status_code == 200 and "public" in res.headers["cache-control"]
    body = res.json()
    assert body["on_sale"] is False  # nothing is sold before billing (Track H)
    by_tier = {p["tier"]: p["limits"] for p in body["plans"]}
    assert list(by_tier) == ["free", "pro"]
    for tier, limits in by_tier.items():
        expected = policy.limits_for(tier)  # type: ignore[arg-type]
        assert limits["live_starts"] == expected.live_starts
        assert limits["ai_messages_per_day"] == expected.ai_messages_per_day
        assert "budgeted" not in limits
    assert 0 < body["free_live_drills"] < body["live_drills"]


def test_my_plan_shows_each_allowance(api: TestClient, seeded: AsyncSession, auth) -> None:  # type: ignore[no-untyped-def]
    assert api.get("/v1/me/plan").status_code == 401
    _, headers = _player(api, auth, "meter-reader")
    mine = api.get("/v1/me/plan", headers=headers).json()
    assert (mine["tier"], mine["valid_until"], mine["on_sale"]) == ("free", None, False)
    allowances = {a["key"]: a for a in mine["allowances"]}
    assert set(allowances) == {
        "live_starts",
        "sandbox_minutes",
        "ai_messages",
        "postmortem_reviews",
    }
    starts = allowances["live_starts"]
    assert (starts["used"], starts["limit"], starts["period"]) == (0, 3, "week")
    assert starts["resets_at"] is not None
    assert allowances["ai_messages"]["limit"] == 20


async def test_admins_grant_pro_until_a_day_and_take_it_back(
    api: TestClient, seeded: AsyncSession, auth, root_admin
) -> None:  # type: ignore[no-untyped-def]
    root = root_admin()
    user, headers = _player(api, auth, "play-tester")
    # Players can't grant themselves anything.
    body = {"plan": "pro", "until": _ist_today(), "note": "playtest"}
    assert api.put(f"/v1/admin/users/{user}/plan", json=body, headers=headers).status_code == 403

    granted = api.put(f"/v1/admin/users/{user}/plan", json=body, headers=root)
    assert granted.status_code == 200, granted.text
    assert granted.json()["plan"] == "pro"
    # The grant runs through its last day, India time.
    until = datetime.fromisoformat(granted.json()["plan_until"])
    assert until.astimezone(policy.IST).hour == 0
    assert until.astimezone(policy.IST).date().isoformat() > _ist_today()

    mine = api.get("/v1/me/plan", headers=headers).json()
    assert mine["tier"] == "pro" and mine["valid_until"] is not None
    assert {a["key"]: a["limit"] for a in mine["allowances"]}["live_starts"] == 10
    # A Pro drill is now playable, and no prompt shows.
    check = api.get("/v1/scenarios/big-sale-meltdown/play", headers=headers).json()
    assert check["tier"] == "pro" and check["upgrade"] is False

    listed = api.get("/v1/admin/plans", headers=root).json()
    row = next(g for g in listed if g["handle"] == "play-tester")
    assert (row["plan"], row["active"], row["note"], row["granted_by"]) == (
        "pro",
        True,
        "playtest",
        "root-admin",
    )

    # Taking it away: free again, and both changes are in the audit log.
    back = {"plan": "free", "note": "playtest over"}
    assert api.put(f"/v1/admin/users/{user}/plan", json=back, headers=root).json()["plan"] == "free"
    assert api.get("/v1/me/plan", headers=headers).json()["tier"] == "free"
    entries = (
        await seeded.scalars(
            select(AuditLog).where(AuditLog.action == "user.plan").order_by(AuditLog.id)
        )
    ).all()
    assert [e.data["to"]["plan"] for e in entries] == ["pro", "free"]
    assert entries[0].data["from"]["plan"] == "free" and entries[0].data["note"] == "playtest"


async def test_an_expired_grant_counts_as_free(
    api: TestClient, seeded: AsyncSession, auth, root_admin
) -> None:  # type: ignore[no-untyped-def]
    root = root_admin()
    user, headers = _player(api, auth, "lapsed-pro")
    body = {"plan": "pro", "until": _ist_today(), "note": "founder"}
    api.put(f"/v1/admin/users/{user}/plan", json=body, headers=root)
    await seeded.execute(
        update(Entitlement)
        .where(Entitlement.user_id == user)
        .values(valid_until=datetime.now(UTC) - timedelta(minutes=1))
    )
    await seeded.commit()
    assert api.get("/v1/me/plan", headers=headers).json()["tier"] == "free"
    check = api.get("/v1/scenarios/big-sale-meltdown/play", headers=headers).json()
    assert check["tier"] == "free"
    row = next(
        g for g in api.get("/v1/admin/plans", headers=root).json() if g["handle"] == "lapsed-pro"
    )
    assert row["active"] is False


def test_grants_check_their_dates(api: TestClient, seeded: AsyncSession, auth, root_admin) -> None:  # type: ignore[no-untyped-def]
    root = root_admin()
    user, _ = _player(api, auth, "dated")
    today = datetime.now(policy.IST).date()
    past = {"plan": "pro", "until": (today - timedelta(days=1)).isoformat(), "note": "x"}
    res = api.put(f"/v1/admin/users/{user}/plan", json=past, headers=root)
    assert (res.status_code, res.json()["code"]) == (400, "grant_in_past")
    far = {"plan": "pro", "until": (today + timedelta(days=800)).isoformat(), "note": "x"}
    assert api.put(f"/v1/admin/users/{user}/plan", json=far, headers=root).json()["code"] == (
        "grant_too_long"
    )
    # A grant needs a reason, and team waits for cohorts.
    assert (
        api.put(
            f"/v1/admin/users/{user}/plan", json={"plan": "pro", "note": ""}, headers=root
        ).status_code
        == 422
    )
    assert (
        api.put(
            f"/v1/admin/users/{user}/plan", json={"plan": "team", "note": "x"}, headers=root
        ).status_code
        == 422
    )
    missing = api.put(
        f"/v1/admin/users/{uuid.uuid4()}/plan", json={"plan": "pro", "note": "x"}, headers=root
    )
    assert missing.status_code == 404


def test_a_playtest_group_at_once(api: TestClient, seeded: AsyncSession, auth, root_admin) -> None:  # type: ignore[no-untyped-def]
    root = root_admin()
    _player(api, auth, "tester-one")
    _, two = _player(api, auth, "Tester-Two")
    body = {
        "plan": "pro",
        "note": "playtest group 1",
        "handles": ["tester-one", "tester-two", "TESTER-ONE", "not-signed-up"],
    }
    res = api.post("/v1/admin/plans/grants", json=body, headers=root)
    assert res.status_code == 200, res.text
    assert res.json() == {"granted": ["Tester-Two", "tester-one"], "unknown": ["not-signed-up"]}
    assert api.get("/v1/me/plan", headers=two).json()["tier"] == "pro"
    bad = {**body, "handles": ["no spaces"]}
    assert api.post("/v1/admin/plans/grants", json=bad, headers=root).status_code == 422


def test_other_problems_carry_no_upgrade(api: TestClient, seeded: AsyncSession, auth) -> None:  # type: ignore[no-untyped-def]
    """`upgrade` is only on refusals Pro lifts (devgrill.domain.entitlements.upgrade_helps)."""
    _, headers = _player(api, auth, "no-prompt")
    res = api.get("/v1/scenarios/no-such-drill/play", headers=headers)
    assert res.status_code == 404 and "upgrade" not in res.json()
