"""plan grants: who gave a user their plan, why, and when it last changed (ADR 025)

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-13

Safe-migration checklist (docs/runbooks/safe-migrations.md):
- [x] new columns on an existing table are nullable, or have a default (`now()` is evaluated
      once, so adding updated_at does not rewrite the table)
- [x] lock_timeout is set before the DDL
- [x] the new foreign key (granted_by) has an index; entitlements is one row per user and
      small, so a plain CREATE INDEX is fine
- [x] no enum types, no circular foreign keys
- [x] upgrade -> downgrade -> upgrade runs in CI; `alembic check` is clean
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("SET lock_timeout = '5s'")
    op.add_column("entitlements", sa.Column("granted_by", sa.Uuid(), nullable=True), schema="app")
    op.add_column("entitlements", sa.Column("note", sa.Text(), nullable=True), schema="app")
    op.add_column(
        "entitlements",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema="app",
    )
    op.create_foreign_key(
        op.f("fk_entitlements_granted_by_profiles"),
        "entitlements",
        "profiles",
        ["granted_by"],
        ["user_id"],
        source_schema="app",
        referent_schema="app",
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_entitlements_granted_by"), "entitlements", ["granted_by"], schema="app"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_entitlements_granted_by"), table_name="entitlements", schema="app")
    op.drop_constraint(
        op.f("fk_entitlements_granted_by_profiles"), "entitlements", schema="app", type_="foreignkey"
    )
    op.drop_column("entitlements", "updated_at", schema="app")
    op.drop_column("entitlements", "note", schema="app")
    op.drop_column("entitlements", "granted_by", schema="app")
