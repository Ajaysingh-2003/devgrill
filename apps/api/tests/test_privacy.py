"""Export, erase and retention (ADR 022) against real Postgres and the object store."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from devgrill.config import Settings
from devgrill.domain.enums import AttemptMode, AttemptState
from devgrill.infra import privacy
from devgrill.infra.models import (
    Attempt,
    AttemptEvent,
    Cohort,
    CohortMember,
    LlmCall,
    NotificationSent,
    Profile,
    Recording,
    ScenarioVersion,
)
from devgrill.infra.objectstore import ObjectStore, ObjectStoreError
from devgrill_api.auth import internal

pytestmark = pytest.mark.integration

SECRET = "test-secret-" + "x" * 40


def _signed(body: dict[str, object], secret: str = SECRET) -> dict[str, object]:
    raw = json.dumps(body).encode()
    stamp = int(time.time())
    return {
        "content": raw,
        "headers": {
            "content-type": "application/json",
            "x-devgrill-timestamp": str(stamp),
            "x-devgrill-signature": internal.sign(secret, stamp, raw),
        },
    }


async def _world(session: AsyncSession, store: ObjectStore) -> dict[str, Any]:
    """Two players who share a cohort (owned by Asha); Asha has an attempt with a recording."""
    version = await session.scalar(select(ScenarioVersion.id).limit(1))
    asha, bo = uuid.uuid4(), uuid.uuid4()
    for uid, handle in ((asha, "asha"), (bo, "bo")):
        session.add(
            Profile(
                user_id=uid, handle=handle, display_name=handle.title(), email=f"{handle}@x.test"
            )
        )
    await session.flush()
    cohort = Cohort(name="Batch 1", invite_code=uuid.uuid4().hex[:8], owner_id=asha)
    session.add(cohort)
    await session.flush()
    session.add_all(
        [
            CohortMember(cohort_id=cohort.id, user_id=asha),
            CohortMember(cohort_id=cohort.id, user_id=bo),
        ]
    )
    attempts = {}
    for uid in (asha, bo):
        attempt = Attempt(
            user_id=uid,
            scenario_version_id=version,
            mode=AttemptMode.GUIDED,
            state=AttemptState.RESOLVED,
        )
        session.add(attempt)
        await session.flush()
        attempts[uid] = attempt.id
        session.add(AttemptEvent(attempt_id=attempt.id, type="action", payload={"who": str(uid)}))
    key = f"recordings/test/{uuid.uuid4().hex}.cast"
    await store.put(key, b"terminal cast")
    session.add(Recording(attempt_id=attempts[asha], kind="terminal", object_key=key, bytes=13))
    session.add(LlmCall(feature="coach", model="m", prompt_version="1", status="ok", user_id=asha))
    await session.commit()
    return {"asha": asha, "bo": bo, "key": key, "attempts": attempts, "cohort": cohort.id}


def _store(settings: Settings) -> ObjectStore:
    return ObjectStore.from_settings(settings)


async def test_export_has_your_rows_and_nobody_elses(
    api: TestClient, api_settings: Settings, seeded: AsyncSession, auth
) -> None:  # type: ignore[no-untyped-def]
    w = await _world(seeded, _store(api_settings))
    res = api.get("/v1/me/export", headers=auth(w["asha"]))
    assert res.status_code == 200, res.text
    assert res.headers["content-disposition"].startswith('attachment; filename="devgrill-asha-')
    assert res.headers["cache-control"] == "no-store"
    data = res.json()
    tables = data["tables"]
    assert [p["handle"] for p in tables["profiles"]] == ["asha"]
    assert [a["id"] for a in tables["attempts"]] == [str(w["attempts"][w["asha"]])]
    assert [e["payload"]["who"] for e in tables["attempt_events"]] == [str(w["asha"])]
    # The cohort Asha owns is hers; Bo's membership of it is not.
    assert [m["user_id"] for m in tables["cohort_members"]] == [str(w["asha"])]
    assert len(tables["cohorts"]) == 1 and len(tables["llm_calls"]) == 1
    assert "guest_token_hash" not in json.dumps(tables)
    assert str(w["bo"]) not in json.dumps(tables)


def test_every_table_that_cascades_from_a_profile_is_exported() -> None:
    """A new table linked to a player is exported (and erased) without a list to update."""
    from devgrill.infra.db import Base

    owned = privacy.owned_tables()
    for table in Base.metadata.sorted_tables:
        if any(
            fk.ondelete == "CASCADE" and fk.column.table.name in owned for fk in table.foreign_keys
        ):
            assert table.name in owned, table.name


async def test_deleting_an_account_erases_everything_of_theirs(
    api: TestClient, api_settings: Settings, seeded: AsyncSession
) -> None:
    store = _store(api_settings)
    w = await _world(seeded, store)
    body = {"user_id": str(w["asha"])}
    assert api.post("/internal/users/delete", **_signed(body, secret="wrong")).status_code == 401  # type: ignore[arg-type]
    res = api.post("/internal/users/delete", **_signed(body))  # type: ignore[arg-type]
    assert res.status_code == 200, res.text
    assert res.json() == {
        "profile_deleted": True,
        "attempts": 1,
        "recordings": 1,
        "recordings_failed": 0,
    }

    seeded.expire_all()
    assert await seeded.get(Profile, w["asha"]) is None
    assert await seeded.get(Attempt, w["attempts"][w["asha"]]) is None
    left = await seeded.scalar(
        select(func.count())
        .select_from(AttemptEvent)
        .where(AttemptEvent.attempt_id == w["attempts"][w["asha"]])
    )
    assert left == 0
    with pytest.raises(ObjectStoreError):
        await store.get(str(w["key"]))
    # Bo, and the usage record (now unlinked), stay.
    assert await seeded.get(Profile, w["bo"]) is not None
    assert await seeded.get(Attempt, w["attempts"][w["bo"]]) is not None
    calls = (await seeded.scalars(select(LlmCall))).all()
    assert [c.user_id for c in calls] == [None]
    # Asha's cohort went with her, and Bo's membership of it.
    assert (await seeded.scalars(select(CohortMember))).all() == []
    again = api.post("/internal/users/delete", **_signed(body))  # type: ignore[arg-type]
    assert again.json()["profile_deleted"] is False


async def test_retention_deletes_only_what_is_past_its_time(
    api_settings: Settings, seeded: AsyncSession
) -> None:
    store = _store(api_settings)
    version = await seeded.scalar(select(ScenarioVersion.id).limit(1))
    now = datetime.now(UTC)
    old_guest = Attempt(
        guest_token_hash="old",
        scenario_version_id=version,
        mode=AttemptMode.GUIDED,
        state=AttemptState.EXPIRED,
        started_at=now - timedelta(days=31),
    )
    new_guest = Attempt(
        guest_token_hash="new",
        scenario_version_id=version,
        mode=AttemptMode.GUIDED,
        state=AttemptState.EXPIRED,
        started_at=now - timedelta(days=2),
    )
    seeded.add_all([old_guest, new_guest])
    user = uuid.uuid4()
    seeded.add(Profile(user_id=user, handle="keeper", display_name="Keeper"))
    await seeded.flush()
    old_key, new_key = (f"recordings/test/{uuid.uuid4().hex}.cast" for _ in range(2))
    for key in (old_key, new_key):
        await store.put(key, b"x")
    seeded.add(
        Recording(
            attempt_id=new_guest.id,
            kind="terminal",
            object_key=old_key,
            bytes=1,
            created_at=now - timedelta(days=91),
        )
    )
    seeded.add(Recording(attempt_id=new_guest.id, kind="terminal", object_key=new_key, bytes=1))
    seeded.add(
        NotificationSent(
            user_id=user,
            kind="digest",
            day=date.today() - timedelta(days=100),
            sent_at=now - timedelta(days=100),
        )
    )
    seeded.add(NotificationSent(user_id=user, kind="digest", day=date.today(), sent_at=now))
    await seeded.commit()

    old_id, new_id = old_guest.id, new_guest.id
    swept = await privacy.sweep(seeded, store)
    await seeded.commit()
    assert (swept.guest_attempts, swept.recordings, swept.notifications) == (1, 1, 1)
    seeded.expire_all()
    assert await seeded.get(Attempt, old_id) is None
    assert await seeded.get(Attempt, new_id) is not None
    with pytest.raises(ObjectStoreError):
        await store.get(old_key)
    assert await store.get(new_key) == b"x"
    # A second run finds nothing more to do.
    again = await privacy.sweep(seeded, store)
    assert (again.guest_attempts, again.recordings, again.notifications) == (0, 0, 0)
