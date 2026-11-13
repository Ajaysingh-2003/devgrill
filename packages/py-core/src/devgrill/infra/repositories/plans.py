"""Plans: who is on which plan, and the admin grants that change it (ADR 013, ADR 025).

Until billing (Track H) a plan changes only when an admin grants it. A grant past its
`valid_until` counts as free; the row stays, so who gave it and why is still readable.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from devgrill.domain.enums import Plan
from devgrill.infra.models import Entitlement, Profile


def effective(row: Entitlement | None, now: datetime) -> Plan:
    """The plan in force: free when there is no row or the grant has run out."""
    if row is None or (row.valid_until is not None and row.valid_until <= now):
        return Plan.FREE
    return row.plan


async def current(
    session: AsyncSession, user_id: uuid.UUID, now: datetime
) -> tuple[Plan, Entitlement | None]:
    row = await session.get(Entitlement, user_id)
    return effective(row, now), row


async def grant(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    plan: Plan,
    valid_until: datetime | None,
    note: str | None,
    actor: uuid.UUID,
) -> tuple[Entitlement, dict[str, Any]]:
    """Set a user's plan (free takes it away). Returns the row and what it was before, for the
    audit log. Limit overrides in `limits` are kept: they are per user, not per plan."""
    await session.execute(insert(Entitlement).values(user_id=user_id).on_conflict_do_nothing())
    row = await session.get(Entitlement, user_id, with_for_update=True, populate_existing=True)
    assert row is not None
    before = {
        "plan": row.plan.value,
        "valid_until": row.valid_until.isoformat() if row.valid_until else None,
    }
    row.plan = plan
    row.valid_until = None if plan is Plan.FREE else valid_until
    row.note = note
    row.granted_by = actor
    await session.flush()
    return row, before


@dataclass(frozen=True, slots=True)
class GrantRow:
    entitlement: Entitlement
    handle: str
    display_name: str
    granted_by: str | None


async def granted(session: AsyncSession) -> list[GrantRow]:
    """Everyone with a plan other than free, expired grants included, newest change first."""
    granter = aliased(Profile)
    rows = await session.execute(
        select(Entitlement, Profile.handle, Profile.display_name, granter.handle)
        .join(Profile, Profile.user_id == Entitlement.user_id)
        .outerjoin(granter, granter.user_id == Entitlement.granted_by)
        .where(Entitlement.plan != Plan.FREE)
        .order_by(Entitlement.updated_at.desc())
        .limit(500)
    )
    return [GrantRow(e, h, d, g) for e, h, d, g in rows.all()]
