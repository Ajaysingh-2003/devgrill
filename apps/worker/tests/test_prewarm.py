"""The Daily's pre-warmed pool (ADR 019) against real Postgres and Valkey, with a fake Docker:
what gets booted, claimed, kept and destroyed, and how a claimed sandbox is played."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

import pytest
from conftest import valkey_url_for_tests
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from temporalio.testing import ActivityEnvironment

from devgrill.config import Settings
from devgrill.domain.enums import AttemptMode, AttemptState, ChallengeKind
from devgrill.infra import db
from devgrill.infra.models import Attempt, Challenge, SandboxSession, Scenario
from devgrill.infra.repositories import challenges
from devgrill.sandbox.compose import project_name
from devgrill.sandbox.content import load_bundle
from devgrill.sandbox.driver import SandboxHandle
from devgrill.sandbox.lifecycle import LifecycleInput
from devgrill_content.seed import seed
from devgrill_worker.prewarm import CLAIMED, PREFIX, Pool, PrewarmActivities, boot_key
from devgrill_worker.sandbox_activities import SandboxActivities, TeardownInput

pytestmark = pytest.mark.integration

CONTENT = Path(__file__).resolve().parents[3] / "content"


class FakeDocker:
    """Just enough of the ComposeDriver: which sandboxes exist, and what was done to them."""

    def __init__(self) -> None:
        self.sandboxes: set[str] = set()
        self.calls: list[tuple[str, str]] = []
        self.healthy = True

    async def create(
        self, spec: Any, progress: Any = None, *, ref: str | None = None, repos: bool = True
    ) -> SandboxHandle:
        name = ref or project_name(spec.attempt_id)
        self.sandboxes.add(name)
        self.calls.append(("create" if repos else "create-warm", name))
        return SandboxHandle(spec.attempt_id, name)

    async def destroy(self, handle: SandboxHandle) -> None:
        self.sandboxes.discard(handle.ref)
        self.calls.append(("destroy", handle.ref))

    async def list_sandboxes(self) -> list[str]:
        return sorted(self.sandboxes)

    async def ready(self, handle: SandboxHandle) -> bool:
        return self.healthy and handle.ref in self.sandboxes

    async def init_repos(self, handle: SandboxHandle, bundle: Any) -> None:
        self.calls.append(("init_repos", handle.ref))

    async def apply_fault(self, handle: SandboxHandle, *args: Any) -> None:
        self.calls.append(("fault", handle.ref))

    async def start_load(self, handle: SandboxHandle, bundle: Any) -> None:
        self.calls.append(("load", handle.ref))

    async def usage(self, handle: SandboxHandle) -> Any:
        raise RuntimeError("no usage in tests")


@pytest.fixture
async def world(db_engine: AsyncEngine, db_session: AsyncSession):  # type: ignore[no-untyped-def]
    await seed(db_session, CONTENT)
    # Today's Daily is TTL zero (whatever the rotation would pick).
    found = await challenges.current(db_session, ChallengeKind.DAILY)
    assert found is not None
    version = await db_session.scalar(
        select(Scenario.current_version_id).where(Scenario.slug == "ttl-zero")
    )
    await db_session.execute(
        update(Challenge).where(Challenge.id == found[0].id).values(scenario_version_id=version)
    )
    await db_session.commit()
    valkey = Redis.from_url(valkey_url_for_tests(), decode_responses=True)
    await valkey.flushdb()
    docker = FakeDocker()
    factory = db.create_session_factory(db_engine)
    bundles = {slug: load_bundle(CONTENT, slug) for slug in ("ttl-zero", "pool-party")}
    settings = Settings(_env_file=None, sandbox_prewarm_daily=1)  # type: ignore[call-arg]
    pool = Pool(valkey)
    warm = PrewarmActivities(
        settings=settings,
        driver=docker,  # type: ignore[arg-type]
        session_factory=factory,
        pool=pool,
        load=bundles.__getitem__,
    )
    sandbox = SandboxActivities(
        settings=settings,
        driver=docker,  # type: ignore[arg-type]
        session_factory=factory,
        valkey=None,
        bundle_loader=bundles.__getitem__,
        pool=pool,
    )
    yield {
        "warm": warm,
        "sandbox": sandbox,
        "docker": docker,
        "pool": pool,
        "valkey": valkey,
        "session": db_session,
        "settings": settings,
    }
    await valkey.flushdb()
    await valkey.aclose()


async def _attempt(session: AsyncSession, slug: str = "ttl-zero") -> uuid.UUID:
    version = await session.scalar(select(Scenario.current_version_id).where(Scenario.slug == slug))
    attempt = Attempt(
        guest_token_hash=uuid.uuid4().hex,
        scenario_version_id=version,
        mode=AttemptMode.GUIDED,
        state=AttemptState.PROVISIONING,
    )
    session.add(attempt)
    await session.commit()
    return attempt.id


def _lifecycle(attempt_id: uuid.UUID, slug: str = "ttl-zero") -> LifecycleInput:
    return LifecycleInput(
        attempt_id=str(attempt_id), scenario_slug=slug, tier="free", ttl_minutes=30, idle_minutes=8
    )


async def test_the_pool_keeps_todays_drill_booted_without_its_history(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    first = await env.run(world["warm"].reconcile)
    assert (first.slug, first.ready, len(first.booted)) == ("ttl-zero", 1, 1)
    [ref] = first.booted
    assert ref.startswith(PREFIX)
    # Booted, but its git history waits for a claim (it is dated from "now").
    assert world["docker"].calls == [("create-warm", ref)]
    again = await env.run(world["warm"].reconcile)
    assert (again.ready, again.booted, again.destroyed) == (1, [], [])


async def test_a_claim_takes_the_warm_sandbox_once_and_plays_it(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    [ref] = (await env.run(world["warm"].reconcile)).booted
    docker, session = world["docker"], world["session"]
    attempt_id = await _attempt(session)

    provisioned = await env.run(world["sandbox"].provision, _lifecycle(attempt_id))
    assert provisioned.ref == ref
    # No boot: only the history, then the drill's faults and its traffic, on the warm one.
    assert ("create", project_name(str(attempt_id))) not in docker.calls
    assert docker.calls[-3:] == [("init_repos", ref), ("fault", ref), ("load", ref)]
    row = await session.scalar(
        select(SandboxSession).where(SandboxSession.attempt_id == attempt_id)
    )
    assert row is not None and row.external_ref == ref and row.resources["prewarmed"] is True

    # Nobody else gets it, and the pool doesn't take it back while it's being played.
    assert await world["pool"].claim("ttl-zero", str(uuid.uuid4())) is None
    refilled = await env.run(world["warm"].reconcile)
    assert ref not in refilled.destroyed and len(refilled.booted) == 1

    # Teardown destroys the warm sandbox by its own name, and the pool forgets it.
    await env.run(world["sandbox"].teardown, TeardownInput(str(attempt_id), "expired", "test"))
    assert ("destroy", ref) in docker.calls
    assert not await world["valkey"].hexists(CLAIMED, ref)


async def test_an_unusable_warm_sandbox_falls_back_to_a_cold_boot(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    [ref] = (await env.run(world["warm"].reconcile)).booted
    world["docker"].healthy = False
    attempt_id = await _attempt(world["session"])
    provisioned = await env.run(world["sandbox"].provision, _lifecycle(attempt_id))
    assert provisioned.ref == project_name(str(attempt_id))
    assert ("destroy", ref) in world["docker"].calls
    assert ("create", project_name(str(attempt_id))) in world["docker"].calls


async def test_other_drills_boot_cold(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    [ref] = (await env.run(world["warm"].reconcile)).booted
    attempt_id = await _attempt(world["session"], "pool-party")
    provisioned = await env.run(world["sandbox"].provision, _lifecycle(attempt_id, "pool-party"))
    assert provisioned.ref == project_name(str(attempt_id))
    assert ref in world["docker"].sandboxes  # still waiting for today's drill


async def test_a_new_day_or_changed_content_replaces_the_pool(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    [old] = (await env.run(world["warm"].reconcile)).booted
    session = world["session"]
    version = await session.scalar(
        select(Scenario.current_version_id).where(Scenario.slug == "pool-party")
    )
    await session.execute(
        update(Challenge)
        .where(Challenge.kind == ChallengeKind.DAILY)
        .values(scenario_version_id=version)
    )
    await session.commit()
    after = await env.run(world["warm"].reconcile)
    assert after.slug == "pool-party" and old in after.destroyed and len(after.booted) == 1

    # Booted from other content (another base app version): taken back and replaced.
    [current] = after.booted
    await world["valkey"].hset(
        "prewarm:meta", current, json.dumps({"slug": "pool-party", "key": "stale", "at": 0})
    )
    again = await env.run(world["warm"].reconcile)
    assert current in again.destroyed and len(again.booted) == 1
    assert boot_key(load_bundle(CONTENT, "pool-party")) != "stale"


async def test_lost_track_of_sandboxes_are_destroyed_and_owned_ones_kept(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    docker, valkey, session = world["docker"], world["valkey"], world["session"]
    docker.sandboxes |= {f"{PREFIX}orphan0000", f"{PREFIX}lostclaim0", f"{PREFIX}playing000"}
    # Claimed long ago and never reached a session: its worker died mid-provision.
    await valkey.hset(
        CLAIMED, f"{PREFIX}lostclaim0", json.dumps({"attempt": "x", "at": time.time() - 3600})
    )
    # Claimed long ago, but an attempt is playing it.
    attempt_id = await _attempt(session)
    await valkey.hset(
        CLAIMED,
        f"{PREFIX}playing000",
        json.dumps({"attempt": str(attempt_id), "at": time.time() - 3600}),
    )
    from datetime import UTC, datetime, timedelta

    session.add(
        SandboxSession(
            attempt_id=attempt_id,
            driver="compose",
            host="local",
            external_ref=f"{PREFIX}playing000",
            state="active",
            resources={},
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
    )
    await session.commit()
    done = await env.run(world["warm"].reconcile)
    assert set(done.destroyed) == {f"{PREFIX}orphan0000", f"{PREFIX}lostclaim0"}
    assert f"{PREFIX}playing000" in docker.sandboxes


async def test_size_zero_turns_the_pool_off(world) -> None:  # type: ignore[no-untyped-def]
    env = ActivityEnvironment()
    [ref] = (await env.run(world["warm"].reconcile)).booted
    world["settings"].sandbox_prewarm_daily = 0
    off = await env.run(world["warm"].reconcile)
    assert (off.slug, off.ready, off.destroyed) == (None, 0, [ref])
    assert world["docker"].sandboxes == set()
