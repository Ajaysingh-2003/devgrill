"""Quick Fire runs (ADR 026): server-owned clock and deck, points, strikes, the run's rating,
resuming, retries, late answers, ownership, sharing and the answer-lookup guard."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.infra.models import QuickfireCard, QuickfireRating, QuickfireRun

pytestmark = pytest.mark.integration


def _player(api: TestClient, auth, login: str) -> tuple[uuid.UUID, dict[str, str]]:  # type: ignore[no-untyped-def]
    user = uuid.uuid4()
    headers = auth(user, login=login)
    api.get("/v1/me", headers=headers)
    return user, headers


def _guest(api: TestClient) -> dict[str, str]:
    return {"X-Guest-Token": api.post("/v1/guest-tokens").json()["token"]}


async def _answer_key(session: AsyncSession, card_id: str) -> str:
    return str(
        await session.scalar(select(QuickfireCard.answer).where(QuickfireCard.id == card_id))
    )


def _wrong_key(card: dict[str, Any], right: str) -> str:
    return next(o["key"] for o in card["options"] if o["key"] != right)


async def _answer(
    api: TestClient,
    session: AsyncSession,
    run: dict[str, Any],
    headers: dict[str, str],
    *,
    right: bool,
):  # type: ignore[no-untyped-def]
    served = run["current"]
    key = await _answer_key(session, served["card"]["id"])
    choice = key if right else _wrong_key(served["card"], key)
    return api.post(
        f"/v1/quickfire/runs/{run['id']}/answers",
        json={"position": served["position"], "choice": choice},
        headers=headers,
    )


async def _expire(session: AsyncSession, run_id: str) -> None:
    await session.execute(
        update(QuickfireRun)
        .where(QuickfireRun.id == run_id)
        .values(ends_at=datetime.now(UTC) - timedelta(seconds=30))
    )
    await session.commit()


async def test_a_guest_run_ends_at_three_strikes_with_the_reasons(
    api: TestClient, seeded: AsyncSession
) -> None:
    assert api.post("/v1/quickfire/runs", json={}).status_code == 401
    headers = _guest(api)
    res = api.post("/v1/quickfire/runs", json={"length": "5m"}, headers=headers)
    assert res.status_code == 201, res.text
    run = res.json()
    assert (run["length"], run["strikes_left"], run["finished"]) == ("5m", 3, False)
    assert run["current"]["position"] == 0
    assert all(k not in run["current"]["card"] for k in ("answer", "explanation_md"))
    seen = {run["current"]["card"]["id"]}
    for strike in range(3):
        out = (await _answer(api, seeded, run, headers, right=False)).json()
        assert out["result"]["correct"] is False and out["earned"] == 0
        run = out["run"]
        if strike < 2:
            assert run["current"]["card"]["id"] not in seen  # never twice in a run
            seen.add(run["current"]["card"]["id"])
    assert run["finished"] is True and run["current"] is None
    summary = run["summary"]
    assert (summary["end_reason"], summary["answered"], summary["right"]) == ("strikes", 3, 0)
    assert len(summary["missed"]) == 3 and summary["missed"][0]["explanation_md"]
    # Guests aren't rated.
    assert summary["rating_after"] is None and summary["personal_best"] is False
    again = api.get(f"/v1/quickfire/runs/{run['id']}", headers=headers).json()
    assert again["summary"]["end_reason"] == "strikes"


async def test_a_signed_in_run_scores_rates_and_keeps_a_best(
    api: TestClient, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    user, headers = _player(api, auth, "quick-one")
    assert api.get("/v1/me/quickfire", headers=headers).json()["rating"] is None
    run = api.post("/v1/quickfire/runs", json={}, headers=headers).json()
    for _ in range(4):
        out = (await _answer(api, seeded, run, headers, right=True)).json()
        assert out["result"]["correct"] is True and out["earned"] >= 100
        run = out["run"]
    assert (run["right"], run["streak"], run["strikes_left"]) == (4, 4, 3)
    assert run["points"] >= 4 * 100 + 10 + 20  # the in-a-row bonus from the third answer

    # The clock runs out: the next look at the run finishes it, once.
    await _expire(seeded, run["id"])
    done = api.get(f"/v1/quickfire/runs/{run['id']}", headers=headers).json()
    summary = done["summary"]
    assert summary["end_reason"] == "time" and summary["personal_best"] is True
    assert summary["best_before"] is None
    assert summary["rating_after"] > summary["rating_before"]
    api.get(f"/v1/quickfire/runs/{run['id']}", headers=headers)  # no second rating change
    mine = await seeded.scalar(
        select(QuickfireRating)
        .where(QuickfireRating.user_id == user)
        .execution_options(populate_existing=True)
    )
    assert mine is not None and (mine.runs, mine.best_3m) == (1, run["points"])

    stats = api.get("/v1/me/quickfire", headers=headers).json()
    assert stats["rating"] == summary["rating_after"] and stats["best_3m"] == run["points"]
    assert [r["id"] for r in stats["recent"]] == [run["id"]]

    # Shared by link: the score, never who played.
    share = api.get(f"/v1/share/quickfire/{run['id']}")
    assert share.status_code == 200 and "public" in share.headers["cache-control"]
    assert share.json()["right"] == 4 and "handle" not in share.json()
    # It shows on the profile (here, to its owner).
    profile = api.get("/v1/users/quick-one", headers=headers).json()
    assert profile["quickfire"]["best_3m"] == run["points"]


async def test_late_answers_retries_and_stale_cards(
    api: TestClient, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    _, headers = _player(api, auth, "quick-two")
    run = api.post("/v1/quickfire/runs", json={}, headers=headers).json()
    first = await _answer(api, seeded, run, headers, right=True)
    # A retry of the same answer returns the same result; another choice is refused.
    retry = await _answer(api, seeded, run, headers, right=True)
    assert retry.json()["earned"] == first.json()["earned"]
    assert retry.json()["run"]["right"] == 1
    other = await _answer(api, seeded, run, headers, right=False)
    assert other.json()["code"] == "already_answered"
    stale = api.post(
        f"/v1/quickfire/runs/{run['id']}/answers",
        json={"position": 7, "choice": "a"},
        headers=headers,
    )
    assert stale.json()["code"] == "stale_card"

    run = first.json()["run"]
    await _expire(seeded, run["id"])
    late = await _answer(api, seeded, run, headers, right=True)
    assert (late.status_code, late.json()["code"]) == (409, "run_over")
    # The run was finished all the same, and the late answer didn't count.
    after = api.get(f"/v1/quickfire/runs/{run['id']}", headers=headers).json()
    assert after["finished"] is True and after["summary"]["right"] == 1


async def test_a_new_run_finishes_the_open_one_and_runs_are_private(
    api: TestClient, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    _, headers = _player(api, auth, "quick-three")
    _, stranger = _player(api, auth, "quick-snoop")
    first = api.post("/v1/quickfire/runs", json={"track": "caching"}, headers=headers).json()
    assert first["track_slug"] == "caching" and first["current"]["card"]["track_slug"] == "caching"
    assert api.get(f"/v1/quickfire/runs/{first['id']}", headers=stranger).status_code == 404
    assert api.get(f"/v1/quickfire/runs/{first['id']}", headers=_guest(api)).status_code == 404
    # The open run's card can't be looked up outside the run meanwhile.
    card = first["current"]["card"]["id"]
    lookup = api.post(f"/v1/quickfire/cards/{card}/answer", json={"choice": "a"}, headers=stranger)
    assert (lookup.status_code, lookup.json()["code"]) == (409, "card_in_run")

    api.post("/v1/quickfire/runs", json={}, headers=headers)
    replaced = api.get(f"/v1/quickfire/runs/{first['id']}", headers=headers).json()
    assert replaced["summary"]["end_reason"] == "replaced"
    assert (
        api.post("/v1/quickfire/runs", json={"track": "no-such-track"}, headers=headers).json()[
            "code"
        ]
        == "track_not_found"
    )
    # Unfinished runs never share.
    assert api.get(f"/v1/share/quickfire/{uuid.uuid4()}").status_code == 404
