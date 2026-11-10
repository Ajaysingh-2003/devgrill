"""partition attempt_events by month (phase 8, ADR 021)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-10

The table is rebuilt as a partitioned one: Postgres can't turn a plain table into a
partitioned one in place. The old table is renamed, the new one is made with a partition for
every month it has rows in (and the next three, and a default), the rows are copied with
their ids, the identity continues after the highest id, and the old table is dropped.

Safe-migration checklist (docs/runbooks/safe-migrations.md):
- [x] long locks: the copy holds the old table for its length. Local data is thousands of
      rows (seconds). A large production table would instead attach the old table as one
      partition, after a validated CHECK on its range, with no copy (ADR 021)
- [x] lock_timeout set before touching the hot table
- [x] no column changes: same columns, the primary key gains `ts` (Postgres requires the
      partition key in it). Nothing references attempt_events by foreign key
- [x] the attempt_id foreign key keeps its index (on the parent, so on every partition)
- [x] upgrade -> downgrade -> upgrade runs in CI; `alembic check` is clean
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

from devgrill.infra.partitions import (
    COLUMNS,
    Month,
    create_default_sql,
    create_partition_sql,
    months_to_keep_made,
)

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "attempt_events_unpartitioned"


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"ALTER TABLE app.attempt_events RENAME TO {OLD}")
    op.execute(f"ALTER TABLE app.{OLD} RENAME CONSTRAINT pk_attempt_events TO pk_{OLD}")
    op.execute(
        f"ALTER TABLE app.{OLD} RENAME CONSTRAINT fk_attempt_events_attempt_id_attempts"
        f" TO fk_{OLD}_attempt_id"
    )
    op.execute(f"ALTER INDEX app.ix_attempt_events_attempt_id_ts RENAME TO ix_{OLD}_attempt_id_ts")
    op.execute(
        """
        CREATE TABLE app.attempt_events (
            id bigint GENERATED ALWAYS AS IDENTITY,
            attempt_id uuid NOT NULL,
            ts timestamptz NOT NULL DEFAULT now(),
            type text NOT NULL,
            payload jsonb NOT NULL DEFAULT '{}'::jsonb,
            CONSTRAINT pk_attempt_events PRIMARY KEY (id, ts),
            CONSTRAINT fk_attempt_events_attempt_id_attempts FOREIGN KEY (attempt_id)
                REFERENCES app.attempts (id) ON DELETE CASCADE
        ) PARTITION BY RANGE (ts)
        """
    )
    op.execute("CREATE INDEX ix_attempt_events_attempt_id_ts ON app.attempt_events (attempt_id, ts)")
    oldest = bind.execute(sa.text(f"SELECT min(ts) FROM app.{OLD}")).scalar()
    now = datetime.now(UTC)
    months = months_to_keep_made(now)
    if oldest is not None:  # every month the old rows fall in gets its partition too
        month = Month.of(oldest)
        while month < months[0]:
            months.append(month)
            month = month.plus(1)
    for month in sorted(set(months)):
        op.execute(create_partition_sql(month))
    op.execute(create_default_sql())
    op.execute(
        f"INSERT INTO app.attempt_events ({COLUMNS}) OVERRIDING SYSTEM VALUE"
        f" SELECT {COLUMNS} FROM app.{OLD}"
    )
    op.execute(
        "SELECT setval(pg_get_serial_sequence('app.attempt_events', 'id'),"
        " coalesce((SELECT max(id) FROM app.attempt_events), 0) + 1, false)"
    )
    op.execute(f"DROP TABLE app.{OLD}")


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"ALTER TABLE app.attempt_events RENAME TO {OLD}")
    op.execute(f"ALTER TABLE app.{OLD} RENAME CONSTRAINT pk_attempt_events TO pk_{OLD}")
    op.execute(
        f"ALTER TABLE app.{OLD} RENAME CONSTRAINT fk_attempt_events_attempt_id_attempts"
        f" TO fk_{OLD}_attempt_id"
    )
    op.execute(f"ALTER INDEX app.ix_attempt_events_attempt_id_ts RENAME TO ix_{OLD}_attempt_id_ts")
    op.execute(
        """
        CREATE TABLE app.attempt_events (
            id bigint GENERATED ALWAYS AS IDENTITY,
            attempt_id uuid NOT NULL,
            ts timestamptz NOT NULL DEFAULT now(),
            type text NOT NULL,
            payload jsonb NOT NULL DEFAULT '{}'::jsonb,
            CONSTRAINT pk_attempt_events PRIMARY KEY (id),
            CONSTRAINT fk_attempt_events_attempt_id_attempts FOREIGN KEY (attempt_id)
                REFERENCES app.attempts (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_attempt_events_attempt_id_ts ON app.attempt_events (attempt_id, ts)")
    op.execute(
        f"INSERT INTO app.attempt_events ({COLUMNS}) OVERRIDING SYSTEM VALUE"
        f" SELECT {COLUMNS} FROM app.{OLD}"
    )
    op.execute(
        "SELECT setval(pg_get_serial_sequence('app.attempt_events', 'id'),"
        " coalesce((SELECT max(id) FROM app.attempt_events), 0) + 1, false)"
    )
    op.execute(f"DROP TABLE app.{OLD}")
