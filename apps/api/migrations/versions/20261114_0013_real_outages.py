"""real outages: which ones each player was shown, when the next is due, and the scenario flag (ADR 027)

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-14

Safe-migration checklist (docs/runbooks/safe-migrations.md):
- [x] two new tables: nothing reads them yet, so the lock rules don't apply
- [x] scenarios.real_outage is added with a constant default (no table rewrite); lock_timeout
      is set first
- [x] no enum types, no circular foreign keys
- [x] every foreign key has an index (user_id leads both primary keys; scenario_id has its own)
- [x] upgrade -> downgrade -> upgrade runs in CI; `alembic check` is clean
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET lock_timeout = '5s'")
    op.create_table(
        "outage_schedules",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("next_on", sa.Date(), nullable=False),
        sa.Column("last_shown_on", sa.Date(), nullable=True),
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
            name=op.f("fk_outage_schedules_user_id_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_outage_schedules")),
        schema="app",
    )
    op.create_table(
        "outage_deliveries",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("scenario_id", sa.Uuid(), nullable=False),
        sa.Column(
            "first_shown_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_shown_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("times_shown", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["scenario_id"],
            ["app.scenarios.id"],
            name=op.f("fk_outage_deliveries_scenario_id_scenarios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["app.profiles.user_id"],
            name=op.f("fk_outage_deliveries_user_id_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "scenario_id", name=op.f("pk_outage_deliveries")),
        schema="app",
    )
    op.create_index(
        op.f("ix_outage_deliveries_scenario_id"),
        "outage_deliveries",
        ["scenario_id"],
        unique=False,
        schema="app",
    )
    op.add_column(
        "scenarios",
        sa.Column("real_outage", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="app",
    )


def downgrade() -> None:
    op.drop_column("scenarios", "real_outage", schema="app")
    op.drop_index(
        op.f("ix_outage_deliveries_scenario_id"), table_name="outage_deliveries", schema="app"
    )
    op.drop_table("outage_deliveries", schema="app")
    op.drop_table("outage_schedules", schema="app")
