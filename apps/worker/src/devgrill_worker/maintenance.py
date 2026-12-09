"""Daily upkeep of the database (Temporal schedule, 03:15 IST, Phase 8).

- partitions: attempt_events' next months are made ahead of time (ADR 021).
- retention: data past its retention period is deleted (ADR 022, PLAN Phase 8 privacy).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
)
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    import structlog
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from devgrill.domain.streaks import DEFAULT_TIMEZONE
    from devgrill.infra import partitions, privacy
    from devgrill.infra.objectstore import ObjectStore

log = structlog.get_logger(__name__)

MAINTENANCE_WORKFLOW = "Maintenance"
MAINTENANCE_SCHEDULE = "maintenance-daily"
#: A quiet hour in India, after the 02:00 content nightly has started.
MAINTENANCE_CRON = "15 3 * * *"
STEP = RetryPolicy(initial_interval=timedelta(seconds=30), maximum_attempts=5)


@dataclass(slots=True)
class MaintenanceResult:
    partitions_made: list[str] = field(default_factory=list)
    # Any, not object: Temporal can't decode a value typed `object` (every sweep failed so).
    swept: dict[str, Any] = field(default_factory=dict)


class MaintenanceActivities:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        store: ObjectStore | None = None,
        retention: privacy.Retention | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.store = store
        self.retention = retention or privacy.Retention()

    @activity.defn(name="maintenance.partitions")
    async def partitions(self) -> list[str]:
        async with self.session_factory() as session, session.begin():
            return await partitions.ensure(session)

    @activity.defn(name="maintenance.retention")
    async def retention_sweep(self) -> dict[str, Any]:
        async with self.session_factory() as session, session.begin():
            swept = await privacy.sweep(session, self.store, policy=self.retention)
        return swept.as_dict()

    def all(self) -> list[Callable[..., Any]]:
        return [self.partitions, self.retention_sweep]


@workflow.defn(name=MAINTENANCE_WORKFLOW)
class Maintenance:
    @workflow.run
    async def run(self) -> MaintenanceResult:
        made: list[str] = await workflow.execute_activity_method(
            MaintenanceActivities.partitions,
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=STEP,
        )
        # Partitions first: retention drops old months, never the ones just made.
        swept: dict[str, Any] = await workflow.execute_activity_method(
            MaintenanceActivities.retention_sweep,
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=STEP,
        )
        return MaintenanceResult(partitions_made=made, swept=swept)


async def ensure_schedule(client: Client, task_queue: str) -> None:
    """Register the daily run once; the first one runs straight away."""
    try:
        await client.create_schedule(
            MAINTENANCE_SCHEDULE,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    MAINTENANCE_WORKFLOW, id=f"{MAINTENANCE_SCHEDULE}-run", task_queue=task_queue
                ),
                spec=ScheduleSpec(
                    cron_expressions=[MAINTENANCE_CRON], time_zone_name=DEFAULT_TIMEZONE
                ),
                policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
            ),
            trigger_immediately=True,
        )
        log.info("maintenance.schedule_created", schedule=MAINTENANCE_SCHEDULE)
    except ScheduleAlreadyRunningError:
        pass
