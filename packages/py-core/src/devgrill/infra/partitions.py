"""Monthly partitions of `app.attempt_events` (ADR 021).

One partition per calendar month in UTC, named `attempt_events_pYYYY_MM`, plus a default
partition that catches anything outside them, so an insert never fails for want of a month.
The daily maintenance job keeps the next months made ahead of time, which keeps the default
empty; rows that land there anyway are moved into their month when it is made.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

import structlog
from sqlalchemy import CursorResult, Result, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

log = structlog.get_logger(__name__)

SCHEMA = "app"
TABLE = "attempt_events"
DEFAULT = f"{TABLE}_default"
#: Months made ahead of the current one: a missed day or two of the job costs nothing.
MONTHS_AHEAD = 3
COLUMNS = "id, attempt_id, ts, type, payload"
#: Scratch table for rows moved out of the default partition.
MOVE = "_attempt_events_move"


@dataclass(frozen=True, slots=True, order=True)
class Month:
    year: int
    month: int

    @classmethod
    def of(cls, at: datetime) -> Month:
        at = at.astimezone(UTC)
        return cls(at.year, at.month)

    def plus(self, months: int) -> Month:
        index = self.year * 12 + (self.month - 1) + months
        return Month(index // 12, index % 12 + 1)

    @property
    def name(self) -> str:
        return f"{TABLE}_p{self.year:04d}_{self.month:02d}"

    @property
    def start(self) -> str:
        return f"{self.year:04d}-{self.month:02d}-01 00:00:00+00"

    @property
    def end(self) -> str:
        return self.plus(1).start

    @property
    def starts_at(self) -> datetime:
        return datetime(self.year, self.month, 1, tzinfo=UTC)


def rows_changed(result: Result[Any]) -> int:
    return int(cast("CursorResult[Any]", result).rowcount or 0)


def months_to_keep_made(now: datetime, ahead: int = MONTHS_AHEAD) -> list[Month]:
    """This month and the next `ahead` ones."""
    first = Month.of(now)
    return [first.plus(i) for i in range(ahead + 1)]


def create_partition_sql(month: Month) -> str:
    return (
        f"CREATE TABLE IF NOT EXISTS {SCHEMA}.{month.name} PARTITION OF {SCHEMA}.{TABLE}"
        f" FOR VALUES FROM ('{month.start}') TO ('{month.end}')"
    )


def create_default_sql() -> str:
    return f"CREATE TABLE IF NOT EXISTS {SCHEMA}.{DEFAULT} PARTITION OF {SCHEMA}.{TABLE} DEFAULT"


async def existing(conn: AsyncConnection | AsyncSession) -> set[str]:
    rows = await conn.execute(
        text(
            "SELECT c.relname FROM pg_inherits i"
            " JOIN pg_class c ON c.oid = i.inhrelid"
            " JOIN pg_class p ON p.oid = i.inhparent"
            " JOIN pg_namespace n ON n.oid = p.relnamespace"
            " WHERE n.nspname = :schema AND p.relname = :table"
        ),
        {"schema": SCHEMA, "table": TABLE},
    )
    return {r[0] for r in rows}


async def ensure_month(conn: AsyncConnection | AsyncSession, month: Month) -> bool:
    """Make one month's partition (True if it was new). Rows already in the default
    partition for that month are moved into it: Postgres refuses the new partition otherwise.

    Every name in these statements is a constant of this module; only the bounds vary, and
    they are bound parameters.
    """
    if month.name in await existing(conn):
        return False
    bounds = {"lo": month.starts_at, "hi": month.plus(1).starts_at}
    in_month = "ts >= :lo AND ts < :hi"
    moved = 0
    if DEFAULT in await existing(conn):
        await conn.execute(text(f"CREATE TEMP TABLE {MOVE} (LIKE {SCHEMA}.{TABLE}) ON COMMIT DROP"))
        moved = rows_changed(
            await conn.execute(
                text(
                    f"WITH out AS (DELETE FROM {SCHEMA}.{DEFAULT} WHERE {in_month}"  # noqa: S608
                    f" RETURNING {COLUMNS}) INSERT INTO {MOVE} ({COLUMNS}) SELECT * FROM out"
                ),
                bounds,
            )
        )
    await conn.execute(text(create_partition_sql(month)))
    if moved:
        await conn.execute(
            text(
                f"INSERT INTO {SCHEMA}.{TABLE} ({COLUMNS}) OVERRIDING SYSTEM VALUE"  # noqa: S608
                f" SELECT {COLUMNS} FROM {MOVE}"
            )
        )
        log.warning("partitions.moved_from_default", partition=month.name, rows=moved)
    await conn.execute(text(f"DROP TABLE IF EXISTS {MOVE}"))
    return True


async def ensure(conn: AsyncConnection | AsyncSession, now: datetime | None = None) -> list[str]:
    """Make this month's and the next months' partitions and the default; return the new
    ones. Run inside one transaction."""
    made: list[str] = []
    await conn.execute(text(create_default_sql()))
    for month in months_to_keep_made(now or datetime.now(UTC)):
        if await ensure_month(conn, month):
            made.append(month.name)
    if made:
        log.info("partitions.created", partitions=made)
    return made


async def drop_before(conn: AsyncConnection | AsyncSession, cutoff: datetime) -> list[str]:
    """Drop whole months that ended before `cutoff` (retention, ADR 021). A month is only
    dropped once all of it is older than the cutoff."""
    dropped: list[str] = []
    keep_from = Month.of(cutoff)
    for name in sorted(await existing(conn)):
        if name == DEFAULT or not name.startswith(f"{TABLE}_p"):
            continue
        year, month = int(name[-7:-3]), int(name[-2:])
        if Month(year, month).plus(1) <= keep_from:
            await conn.execute(text(f"DROP TABLE {SCHEMA}.{name}"))
            dropped.append(name)
    if dropped:
        log.info("partitions.dropped", partitions=dropped)
    return dropped
