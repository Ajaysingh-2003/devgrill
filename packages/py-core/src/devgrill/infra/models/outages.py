"""Real outages (9D, ADR 027): which ones each player has been shown, and when the next is due.

The drills themselves are scenarios with `real_outage` set (catalog.Scenario).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from devgrill.infra.db import Base
from devgrill.infra.models._types import CreatedAt, UpdatedAt, fk, user_fk


class OutageDelivery(Base):
    """A real outage shown to a player: when first and last, and how many times. Being shown
    one is what lets a player open its briefing and start it."""

    __tablename__ = "outage_deliveries"

    user_id: Mapped[uuid.UUID] = mapped_column(user_fk(), primary_key=True)
    scenario_id: Mapped[uuid.UUID] = mapped_column(fk("scenarios.id"), primary_key=True, index=True)
    first_shown_at: Mapped[CreatedAt]
    last_shown_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    times_shown: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))


class OutageSchedule(Base):
    """The day a player's next real outage is due (in their own calendar), and the last day one
    was shown, so a closed modal never comes back the same day."""

    __tablename__ = "outage_schedules"

    user_id: Mapped[uuid.UUID] = mapped_column(user_fk(), primary_key=True)
    next_on: Mapped[date] = mapped_column(Date)
    last_shown_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
