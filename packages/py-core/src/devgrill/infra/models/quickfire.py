"""Quick Fire runs and ratings (ADR 026). The cards themselves live in catalog.QuickfireCard."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, Integer, SmallInteger, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from devgrill.infra.db import Base
from devgrill.infra.models._types import (
    CreatedAt,
    GlickoRating,
    GlickoRd,
    GlickoVol,
    Timestamp,
    UpdatedAt,
    UuidPk,
    fk,
    user_fk,
)


class QuickfireRun(Base):
    """One run: 3 or 5 minutes, three strikes. The server owns the clock (`ends_at`).

    Played signed in (`user_id`) or as a guest (`guest_hash`, like attempts). The tally is kept
    on the row as answers arrive; `finished_at` and `end_reason` are set once it's over, and the
    rating change (signed-in players only) is applied then, exactly once.
    """

    __tablename__ = "quickfire_runs"
    __table_args__ = (
        CheckConstraint("(user_id IS NULL) <> (guest_hash IS NULL)", name="one_owner"),
        CheckConstraint("length IN ('3m', '5m')", name="length_known"),
        CheckConstraint(
            "end_reason IS NULL OR end_reason IN ('time', 'strikes', 'deck', 'replaced')",
            name="end_reason_known",
        ),
        Index("ix_quickfire_runs_user_id_started_at", "user_id", "started_at"),
        Index("ix_quickfire_runs_guest_hash", "guest_hash"),
        # Runs nobody came back to, found by their deadline and finished later.
        Index(
            "ix_quickfire_runs_open",
            "ends_at",
            postgresql_where=text("finished_at IS NULL"),
        ),
    )

    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID | None] = mapped_column(user_fk())
    guest_hash: Mapped[str | None] = mapped_column(Text)
    length: Mapped[str] = mapped_column(Text)
    #: One track, or None for every track.
    track_id: Mapped[uuid.UUID | None] = mapped_column(
        fk("tracks.id", ondelete="SET NULL"), index=True
    )
    started_at: Mapped[CreatedAt]
    ends_at: Mapped[Timestamp]
    right: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    wrong: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    streak: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    best_streak: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    points: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_reason: Mapped[str | None] = mapped_column(Text)
    #: {rating, rd, vol} before and after, for signed-in runs that changed the rating.
    rating_before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    rating_after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class QuickfireRunCard(Base):
    """A card served in a run, in order, and the answer to it (None until answered)."""

    __tablename__ = "quickfire_run_cards"

    run_id: Mapped[uuid.UUID] = mapped_column(fk("quickfire_runs.id"), primary_key=True)
    position: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    card_id: Mapped[uuid.UUID] = mapped_column(fk("quickfire_cards.id"), index=True)
    served_at: Mapped[CreatedAt]
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    choice: Mapped[str | None] = mapped_column(Text)
    correct: Mapped[bool | None] = mapped_column(Boolean)
    points: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class QuickfireRating(Base):
    """A player's Quick Fire rating (Glicko-2, its own number) and personal bests."""

    __tablename__ = "quickfire_ratings"

    user_id: Mapped[uuid.UUID] = mapped_column(user_fk(), primary_key=True)
    rating: Mapped[GlickoRating]
    rd: Mapped[GlickoRd]
    vol: Mapped[GlickoVol]
    runs: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    best_3m: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    best_5m: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
