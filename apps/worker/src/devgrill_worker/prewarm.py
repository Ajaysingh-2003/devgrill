"""A pool of booted sandboxes for today's Daily drill (PLAN Phase 7, ADR 019).

Everyone plays the Daily, so a booted copy of its base app is kept ready. A warm sandbox has
its services up and healthy, and nothing else: no attempt, no faults, no load, and no git
history (that is dated relative to now, so the claim writes it).

Bookkeeping is in Valkey; Docker is the truth about what exists:
  prewarm:ready:<slug>   list of refs ready to claim
  prewarm:meta           ref -> {"slug", "key", "at"}  (key: what it was booted from)
  prewarm:claimed        ref -> {"attempt", "at"}

A claim is one Lua call (pop, then mark claimed), so a sandbox goes to one attempt only. The
`PrewarmPool` workflow runs every two minutes, never two at once, and reconciles: it destroys
warm sandboxes nobody can use any more (yesterday's drill, changed content, lost track of),
and boots new ones up to `sandbox_prewarm_daily`. A claimed sandbox belongs to its attempt,
whose teardown destroys it, unless the claim never reached a session (a crash mid-provision).
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
)
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    import structlog
    from redis.asyncio import Redis
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from devgrill.config import Settings
    from devgrill.domain.enums import ChallengeKind
    from devgrill.infra.models import SandboxSession, Scenario, ScenarioVersion
    from devgrill.infra.repositories import challenges
    from devgrill.sandbox.compose import ComposeDriver
    from devgrill.sandbox.content import Bundle, ContentError
    from devgrill.sandbox.driver import SandboxError, SandboxHandle, SandboxSpec

log = structlog.get_logger(__name__)

PREFIX = "dg-w"
READY = "prewarm:ready:"
META = "prewarm:meta"
CLAIMED = "prewarm:claimed"
POOL_WORKFLOW = "PrewarmPool"
POOL_SCHEDULE = "prewarm-pool"
POOL_EVERY = timedelta(minutes=2)
#: A claim that never reached a sandbox session by then was lost with its worker.
CLAIM_GRACE_S = 15 * 60

_CLAIM = """
local ref = redis.call('RPOP', KEYS[1])
if not ref then return nil end
redis.call('HSET', KEYS[2], ref, ARGV[1])
return {ref, redis.call('HGET', KEYS[3], ref) or ''}
"""


def is_warm(ref: str) -> bool:
    return ref.startswith(PREFIX)


def boot_key(bundle: Bundle) -> str:
    """What a warm sandbox was booted from: a change means it no longer fits the drill."""
    source = json.dumps(
        {"slug": bundle.scenario.slug, "app": bundle.base_app.model_dump(mode="json")},
        sort_keys=True,
    )
    return hashlib.sha256(source.encode()).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class Claimed:
    ref: str
    key: str


class Pool:
    """The Valkey side: claim, offer and forget warm sandboxes."""

    def __init__(self, valkey: Redis) -> None:
        self.valkey = valkey

    async def claim(self, slug: str, attempt_id: str) -> Claimed | None:
        stamp = json.dumps({"attempt": attempt_id, "at": time.time()})
        found = await self.valkey.eval(_CLAIM, 3, READY + slug, CLAIMED, META, stamp)  # type: ignore[misc]
        if not found:
            return None
        ref, meta = (v.decode() if isinstance(v, bytes) else str(v) for v in found)
        key = json.loads(meta).get("key", "") if meta else ""
        return Claimed(ref, key)

    async def offer(self, slug: str, ref: str, key: str) -> None:
        meta = json.dumps({"slug": slug, "key": key, "at": time.time()})
        await self.valkey.hset(META, ref, meta)  # type: ignore[misc]
        await self.valkey.rpush(READY + slug, ref)  # type: ignore[misc]

    async def forget(self, ref: str) -> None:
        await self.valkey.hdel(META, ref)  # type: ignore[misc]
        await self.valkey.hdel(CLAIMED, ref)  # type: ignore[misc]

    async def take_back(self, slug: str, ref: str) -> bool:
        """Remove a ready sandbox from its list: True if it was there (now nobody can claim it)."""
        return bool(await self.valkey.lrem(READY + slug, 0, ref))  # type: ignore[misc]

    async def ready(self, slug: str) -> list[str]:
        return [_text(r) for r in await self.valkey.lrange(READY + slug, 0, -1)]  # type: ignore[misc]

    async def ready_slugs(self) -> list[str]:
        return [_text(k)[len(READY) :] async for k in self.valkey.scan_iter(f"{READY}*")]

    async def meta(self) -> dict[str, dict[str, Any]]:
        raw = await self.valkey.hgetall(META)  # type: ignore[misc]
        return {_text(k): json.loads(v) for k, v in raw.items()}

    async def claimed(self) -> dict[str, dict[str, Any]]:
        raw = await self.valkey.hgetall(CLAIMED)  # type: ignore[misc]
        return {_text(k): json.loads(v) for k, v in raw.items()}


def _text(value: Any) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


@dataclass(slots=True)
class Reconciled:
    slug: str | None
    ready: int
    booted: list[str]
    destroyed: list[str]


class PrewarmActivities:
    def __init__(
        self,
        *,
        settings: Settings,
        driver: ComposeDriver,
        session_factory: async_sessionmaker[AsyncSession],
        pool: Pool,
        load: Any,
    ) -> None:
        self.settings = settings
        self.driver = driver
        self.session_factory = session_factory
        self.pool = pool
        self._load = load

    async def _today(self) -> str | None:
        """Today's Daily drill, if it can be played."""
        async with self.session_factory() as session, session.begin():
            found = await challenges.current(session, ChallengeKind.DAILY)
            if found is None:
                return None
            slug: str | None = await session.scalar(
                select(Scenario.slug)
                .join(ScenarioVersion, ScenarioVersion.scenario_id == Scenario.id)
                .where(ScenarioVersion.id == found[0].scenario_version_id)
            )
            return slug

    async def _in_use(self, ref: str) -> bool:
        async with self.session_factory() as session:
            found = await session.scalar(
                select(SandboxSession.id).where(
                    SandboxSession.external_ref == ref, SandboxSession.destroyed_at.is_(None)
                )
            )
        return found is not None

    async def _destroy(self, ref: str, why: str, destroyed: list[str]) -> None:
        await self.driver.destroy(SandboxHandle(attempt_id="", ref=ref))
        await self.pool.forget(ref)
        destroyed.append(ref)
        log.info("prewarm.destroyed", sandbox=ref, why=why)

    @activity.defn(name="prewarm.reconcile")
    async def reconcile(self) -> Reconciled:
        size = max(0, self.settings.sandbox_prewarm_daily)
        slug = await self._today() if size else None
        bundle = self._bundle(slug)
        key = boot_key(bundle) if bundle else None
        destroyed: list[str] = []
        meta, claimed = await self.pool.meta(), await self.pool.claimed()
        existing = {r for r in await self.driver.list_sandboxes() if is_warm(r)}

        # Lists first: whatever can't be used any more is taken back (so it can't be claimed).
        for listed in await self.pool.ready_slugs():
            for ref in await self.pool.ready(listed):
                fits = listed == slug and meta.get(ref, {}).get("key") == key
                if ref in existing and fits:
                    continue
                if await self.pool.take_back(listed, ref):
                    await self._destroy(ref, "no longer fits today's drill", destroyed)
        ready = set(await self.pool.ready(slug)) if slug else set()

        # Then Docker: a warm sandbox nobody can claim and no attempt owns has to go.
        for ref in sorted(existing - ready - set(destroyed)):
            claim = claimed.get(ref)
            if claim is not None and (
                time.time() - float(claim.get("at", 0)) < CLAIM_GRACE_S or await self._in_use(ref)
            ):
                continue
            await self._destroy(ref, "claimed and lost" if claim else "not tracked", destroyed)

        booted: list[str] = []
        if slug and bundle and key:
            capacity = self.settings.sandbox_max_live + size
            while len(ready) < size and len(await self.driver.list_sandboxes()) < capacity:
                ref = await self._boot(bundle)
                if ref is None:
                    break
                await self.pool.offer(slug, ref, key)
                ready.add(ref)
                booted.append(ref)
        return Reconciled(slug, len(ready), booted, destroyed)

    def _bundle(self, slug: str | None) -> Bundle | None:
        if slug is None:
            return None
        try:
            bundle: Bundle = self._load(slug)
            return bundle
        except (ContentError, ValueError) as exc:
            log.warning("prewarm.no_bundle", slug=slug, error=str(exc))
            return None

    async def _boot(self, bundle: Bundle) -> str | None:
        ref = PREFIX + uuid.uuid4().hex[:10]
        spec = SandboxSpec("", bundle, control_token=uuid.uuid4().hex)
        started = time.monotonic()
        heartbeat = activity.heartbeat if activity.in_activity() else (lambda *_: None)

        async def progress(step: str) -> None:
            heartbeat(step)

        try:
            await self.driver.create(spec, progress, ref=ref, repos=False)
        except SandboxError as exc:
            log.warning("prewarm.boot_failed", sandbox=ref, error=str(exc))
            return None
        log.info(
            "prewarm.booted",
            sandbox=ref,
            slug=bundle.scenario.slug,
            seconds=round(time.monotonic() - started, 1),
        )
        return ref


@workflow.defn(name=POOL_WORKFLOW)
class PrewarmPool:
    @workflow.run
    async def run(self) -> Reconciled:
        return await workflow.execute_activity_method(
            PrewarmActivities.reconcile,
            start_to_close_timeout=timedelta(minutes=15),
            heartbeat_timeout=timedelta(minutes=3),
            retry_policy=RetryPolicy(maximum_attempts=2),
        )


async def ensure_schedule(client: Client, task_queue: str) -> None:
    """Every two minutes; a run still going skips the next one."""
    try:
        await client.create_schedule(
            POOL_SCHEDULE,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    POOL_WORKFLOW, id=f"{POOL_SCHEDULE}-run", task_queue=task_queue
                ),
                spec=ScheduleSpec(intervals=[ScheduleIntervalSpec(every=POOL_EVERY)]),
                policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
            ),
        )
        log.info("prewarm.schedule_created", schedule=POOL_SCHEDULE)
    except ScheduleAlreadyRunningError:
        pass
