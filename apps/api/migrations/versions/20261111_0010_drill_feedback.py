"""drill feedback: a player's three-question read of a drill (phase 8 playtest)

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-11

Safe-migration checklist (docs/runbooks/safe-migrations.md):
- [x] a new table: nothing reads it yet, so the lock rules don't apply
- [x] no enum types, no circular foreign keys
- [x] the foreign key (attempt_id) is the primary key, so it is indexed
- [x] upgrade -> downgrade -> upgrade runs in CI; `alembic check` is clean
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "drill_feedback",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("story_clear", sa.SmallInteger(), nullable=False),
        sa.Column("clues_fair", sa.SmallInteger(), nullable=False),
        sa.Column("check_fair", sa.SmallInteger(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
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
        sa.CheckConstraint(
            "story_clear BETWEEN 1 AND 5 AND clues_fair BETWEEN 1 AND 5"
            " AND check_fair BETWEEN 1 AND 5",
            name=op.f("ck_drill_feedback_scores_1_to_5"),
        ),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["app.attempts.id"],
            name=op.f("fk_drill_feedback_attempt_id_attempts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("attempt_id", name=op.f("pk_drill_feedback")),
        schema="app",
    )


def downgrade() -> None:
    op.drop_table("drill_feedback", schema="app")
