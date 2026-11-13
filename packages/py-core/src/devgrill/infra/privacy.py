"""A user's data: export it, erase it, and delete what is past its retention (ADR 022).

What belongs to a user is read from the schema, not listed by hand, so a new table is
exported and erased without anyone remembering to add it:

- a table with a `CASCADE` foreign key to `profiles` belongs to the user through that column;
- a table with a `CASCADE` foreign key to a table that belongs to the user (an attempt's
  events, a verify run's probe results) belongs to them through it.

A table's own user column always wins over a path through another table: a cohort the user
owns is theirs, its other members' rows are not.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import structlog
from sqlalchemy import ColumnElement, CursorResult, Result, Table, and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

import devgrill.infra.models  # noqa: F401  (registers every table on Base.metadata)
from devgrill.infra import partitions
from devgrill.infra.db import Base
from devgrill.infra.models import (
    Attempt,
    LlmCall,
    NotificationSent,
    Profile,
    QuickfireRun,
    Recording,
)
from devgrill.infra.objectstore import ObjectStore, ObjectStoreError

log = structlog.get_logger(__name__)

ROOT = "profiles"
#: Linked to a user by a SET NULL key (kept, unlinked, when they go), but still about them.
ALSO_EXPORTED = {"llm_calls": "user_id"}
#: Never exported: secrets of our own, not data about the player.
HIDDEN_COLUMNS = {"guest_token_hash", "control_token"}


@dataclass(frozen=True, slots=True)
class Owned:
    """How a table's rows belong to a user: `column` equals the user id, or points at a row
    of `parent` that belongs to them."""

    table: Table
    column: str
    parent: Owned | None = None
    parent_column: str | None = None

    def condition(self, user_id: uuid.UUID) -> ColumnElement[bool]:
        col = self.table.c[self.column]
        if self.parent is None:
            return col == user_id
        assert self.parent_column is not None
        return col.in_(
            select(self.parent.table.c[self.parent_column]).where(self.parent.condition(user_id))
        )


def owned_tables() -> dict[str, Owned]:
    """Every table that holds a user's rows, and how (see the module docstring)."""
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    owned: dict[str, Owned] = {ROOT: Owned(tables[ROOT], "user_id")}
    for name, column in ALSO_EXPORTED.items():
        owned[name] = Owned(tables[name], column)
    changed = True
    while changed:
        changed = False
        for table in tables.values():
            if table.name in owned:
                continue
            cascading = [fk for fk in table.foreign_keys if fk.ondelete == "CASCADE"]
            direct = next((fk for fk in cascading if fk.column.table.name == ROOT), None)
            if direct is not None:
                owned[table.name] = Owned(table, direct.parent.name)
                changed = True
                continue
            via = next((fk for fk in cascading if fk.column.table.name in owned), None)
            if via is not None:
                owned[table.name] = Owned(
                    table, via.parent.name, owned[via.column.table.name], via.column.name
                )
                changed = True
    return owned


def rows_changed(result: Result[Any]) -> int:
    """Rows a DELETE or UPDATE touched (a CursorResult under the hood)."""
    return int(cast("CursorResult[Any]", result).rowcount or 0)


def _plain(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


async def export(session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """Everything stored about the user, table by table, as JSON-ready rows."""
    out: dict[str, Any] = {
        "format": "devgrill-export@1",
        "exported_at": datetime.now(UTC).isoformat(),
        "user_id": str(user_id),
        "tables": {},
    }
    for name, how in sorted(owned_tables().items()):
        columns = [c for c in how.table.columns if c.name not in HIDDEN_COLUMNS]
        query = select(*columns).where(how.condition(user_id))
        if "id" in how.table.c:
            query = query.order_by(how.table.c.id)
        rows = (await session.execute(query)).mappings().all()
        out["tables"][name] = [{k: _plain(v) for k, v in row.items()} for row in rows]
    # What isn't in the database: say where it is, so the export is honest about it.
    out["elsewhere"] = {
        "recordings": "terminal recordings are in object storage; the `recordings` rows "
        "list them, and they are deleted with the account",
        "sign_in": "your GitHub sign-in (name, email, avatar) is held by the sign-in "
        "service and deleted with the account",
        "ai_traces": "AI calls may be traced for debugging; traces are kept 30 days",
    }
    return out


@dataclass(slots=True)
class Erased:
    profile: bool = False
    attempts: int = 0
    recordings: int = 0
    recordings_failed: list[str] = field(default_factory=list)


async def _delete_objects(store: ObjectStore | None, keys: Iterable[str], erased: Erased) -> None:
    for key in keys:
        if store is None:
            erased.recordings_failed.append(key)
            continue
        try:
            await store.delete(key)
            erased.recordings += 1
        except ObjectStoreError as exc:
            log.warning("privacy.object_delete_failed", key=key, error=str(exc)[:200])
            erased.recordings_failed.append(key)


async def erase(session: AsyncSession, store: ObjectStore | None, user_id: uuid.UUID) -> Erased:
    """Delete the user: their recordings' objects, then their profile, which every table
    that belongs to them cascades from. Idempotent: a user already gone erases nothing.
    The caller commits."""
    erased = Erased()
    keys = await session.scalars(
        select(Recording.object_key).where(
            Recording.attempt_id.in_(select(Attempt.id).where(Attempt.user_id == user_id))
        )
    )
    await _delete_objects(store, list(keys), erased)
    erased.attempts = (
        await session.scalar(
            select(func.count()).select_from(Attempt).where(Attempt.user_id == user_id)
        )
        or 0
    )
    result = await session.execute(delete(Profile).where(Profile.user_id == user_id))
    erased.profile = bool(rows_changed(result))
    log.info(
        "privacy.erased",
        user_id=str(user_id),
        attempts=erased.attempts,
        recordings=erased.recordings,
        recordings_failed=len(erased.recordings_failed),
    )
    return erased


# ---------------------------------------------------------------------------- retention


@dataclass(frozen=True, slots=True)
class Retention:
    """How long things are kept (ADR 022; the privacy policy draft quotes these)."""

    #: A guest's attempts: once their token has expired, nobody can claim them.
    guest_attempts_days: int = 30
    #: A guest's Quick Fire runs (ADR 026): the same, and they never count towards anything.
    guest_runs_days: int = 30
    #: The investigation trail (the debrief's replay): whole months older than this go.
    attempt_events_days: int = 395
    #: Terminal recordings (the largest thing we store).
    recordings_days: int = 90
    #: The record of digest emails sent (it keeps the once-a-day rule).
    notifications_days: int = 90
    #: Per-call AI usage (budgets, cost dashboards).
    llm_calls_days: int = 395


@dataclass(slots=True)
class Swept:
    guest_attempts: int = 0
    guest_runs: int = 0
    event_partitions: list[str] = field(default_factory=list)
    recordings: int = 0
    notifications: int = 0
    llm_calls: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "guest_attempts": self.guest_attempts,
            "guest_runs": self.guest_runs,
            "event_partitions": self.event_partitions,
            "recordings": self.recordings,
            "notifications": self.notifications,
            "llm_calls": self.llm_calls,
        }


async def sweep(
    session: AsyncSession,
    store: ObjectStore | None,
    now: datetime | None = None,
    policy: Retention | None = None,
) -> Swept:
    """Delete what is past its retention. The caller commits."""
    now = now or datetime.now(UTC)
    policy = policy or Retention()
    swept = Swept()

    def before(days: int) -> datetime:
        return now - timedelta(days=days)

    # Recordings first: an object's row goes only once the object is gone.
    old = Recording.created_at < before(policy.recordings_days)
    guest_recordings = Recording.attempt_id.in_(
        select(Attempt.id).where(
            Attempt.user_id.is_(None), Attempt.started_at < before(policy.guest_attempts_days)
        )
    )
    rows = (
        await session.execute(
            select(Recording.id, Recording.object_key).where(old | guest_recordings).limit(1000)
        )
    ).all()
    gone: list[uuid.UUID] = []
    for rid, key in rows:
        if store is None:
            break
        try:
            await store.delete(key)
            gone.append(rid)
        except ObjectStoreError as exc:
            log.warning("retention.object_delete_failed", key=key, error=str(exc)[:200])
    if gone:
        await session.execute(delete(Recording).where(Recording.id.in_(gone)))
    swept.recordings = len(gone)

    guests = and_(
        Attempt.user_id.is_(None),
        Attempt.started_at < before(policy.guest_attempts_days),
        # A recording that couldn't be removed keeps its attempt (and row) for the next run.
        ~Attempt.id.in_(select(Recording.attempt_id)),
    )
    swept.guest_attempts = rows_changed(await session.execute(delete(Attempt).where(guests)))
    swept.guest_runs = rows_changed(
        await session.execute(
            delete(QuickfireRun).where(
                QuickfireRun.user_id.is_(None),
                QuickfireRun.started_at < before(policy.guest_runs_days),
            )
        )
    )
    swept.notifications = rows_changed(
        await session.execute(
            delete(NotificationSent).where(
                NotificationSent.sent_at < before(policy.notifications_days)
            )
        )
    )
    swept.llm_calls = rows_changed(
        await session.execute(
            delete(LlmCall).where(LlmCall.created_at < before(policy.llm_calls_days))
        )
    )
    swept.event_partitions = await partitions.drop_before(
        session, before(policy.attempt_events_days)
    )
    log.info("retention.swept", **swept.as_dict())
    return swept
