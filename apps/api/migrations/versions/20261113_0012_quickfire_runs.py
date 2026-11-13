"""quickfire runs: server-timed runs, the cards served in each, and a Quick Fire rating (ADR 026)

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-13

Safe-migration checklist (docs/runbooks/safe-migrations.md):
- [x] three new tables: nothing reads them yet, so the lock rules don't apply
- [x] no enum types (length and end_reason are checked text), no circular foreign keys
- [x] every foreign key has an index (user_id leads ix_quickfire_runs_user_id_started_at;
      run_id leads the run cards' primary key; quickfire_ratings.user_id is its primary key)
- [x] upgrade -> downgrade -> upgrade runs in CI; `alembic check` is clean
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quickfire_ratings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.Float(), server_default=sa.text("1500"), nullable=False),
        sa.Column("rd", sa.Float(), server_default=sa.text("350"), nullable=False),
        sa.Column("vol", sa.Float(), server_default=sa.text("0.06"), nullable=False),
        sa.Column("runs", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("best_3m", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("best_5m", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.profiles.user_id"],
            name=op.f("fk_quickfire_ratings_user_id_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_quickfire_ratings")),
        schema="app",
    )
    op.create_table(
        "quickfire_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("guest_hash", sa.Text(), nullable=True),
        sa.Column("length", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Uuid(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("right", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("wrong", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("streak", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("best_streak", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("points", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column("rating_before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("rating_after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint(
            "end_reason IS NULL OR end_reason IN ('time', 'strikes', 'deck', 'replaced')",
            name=op.f("ck_quickfire_runs_end_reason_known"),
        ),
        sa.CheckConstraint("length IN ('3m', '5m')", name=op.f("ck_quickfire_runs_length_known")),
        sa.CheckConstraint(
            "(user_id IS NULL) <> (guest_hash IS NULL)", name=op.f("ck_quickfire_runs_one_owner")
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["app.tracks.id"],
            name=op.f("fk_quickfire_runs_track_id_tracks"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.profiles.user_id"],
            name=op.f("fk_quickfire_runs_user_id_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quickfire_runs")),
        schema="app",
    )
    op.create_index(
        "ix_quickfire_runs_guest_hash", "quickfire_runs", ["guest_hash"], unique=False, schema="app"
    )
    op.create_index(
        "ix_quickfire_runs_open",
        "quickfire_runs",
        ["ends_at"],
        unique=False,
        schema="app",
        postgresql_where=sa.text("finished_at IS NULL"),
    )
    op.create_index(
        op.f("ix_quickfire_runs_track_id"),
        "quickfire_runs",
        ["track_id"],
        unique=False,
        schema="app",
    )
    op.create_index(
        "ix_quickfire_runs_user_id_started_at",
        "quickfire_runs",
        ["user_id", "started_at"],
        unique=False,
        schema="app",
    )
    op.create_table(
        "quickfire_run_cards",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column(
            "served_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("choice", sa.Text(), nullable=True),
        sa.Column("correct", sa.Boolean(), nullable=True),
        sa.Column("points", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["app.quickfire_cards.id"],
            name=op.f("fk_quickfire_run_cards_card_id_quickfire_cards"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["app.quickfire_runs.id"],
            name=op.f("fk_quickfire_run_cards_run_id_quickfire_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "position", name=op.f("pk_quickfire_run_cards")),
        schema="app",
    )
    op.create_index(
        op.f("ix_quickfire_run_cards_card_id"),
        "quickfire_run_cards",
        ["card_id"],
        unique=False,
        schema="app",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_quickfire_run_cards_card_id"), table_name="quickfire_run_cards", schema="app"
    )
    op.drop_table("quickfire_run_cards", schema="app")
    op.drop_index("ix_quickfire_runs_user_id_started_at", table_name="quickfire_runs", schema="app")
    op.drop_index(op.f("ix_quickfire_runs_track_id"), table_name="quickfire_runs", schema="app")
    op.drop_index(
        "ix_quickfire_runs_open",
        table_name="quickfire_runs",
        schema="app",
        postgresql_where=sa.text("finished_at IS NULL"),
    )
    op.drop_index("ix_quickfire_runs_guest_hash", table_name="quickfire_runs", schema="app")
    op.drop_table("quickfire_runs", schema="app")
    op.drop_table("quickfire_ratings", schema="app")
