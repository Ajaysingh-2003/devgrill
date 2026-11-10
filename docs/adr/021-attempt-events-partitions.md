# 021. attempt_events partitioned by month

- Status: accepted (2026-11-10)
- Deciders: owner
- Related: ADR 011 (data design), PLAN §9.2 and Phase 8 (task 6), docs/runbooks/safe-migrations.md

## Context

`attempt_events` is the investigation trail: every page, command, deploy, teammate's message and state change in an attempt. It is the highest-volume table by far (tens to hundreds of rows per attempt) and grows with play forever. Two things will hurt as it grows:

- **Deleting old trails** row by row (retention, ADR 022) is slow, bloats the table and churns its index.
- **One ever-growing index** on `(attempt_id, ts)` serves every read of a recent attempt.

## Decision

- **Range partitions on `ts`, one per calendar month in UTC,** named `attempt_events_pYYYY_MM`.
- **A default partition** catches anything outside them, so an insert never fails for want of a month.
- **Primary key `(id, ts)`:** Postgres requires the partition key in every unique constraint. `id` stays one identity across partitions, so ids still rise in insert order, and the event stream's `Last-Event-ID` resumption keeps working.
- **The daily `Maintenance` workflow** (Temporal, 03:15 IST) keeps this month and the next three made, which keeps the default empty. If rows did land there, it moves them into their month when it makes it (Postgres refuses the new partition otherwise).
- **Retention drops whole months** (`partitions.drop_before`): only once all of a month is older than the cutoff.
- **The migration (0009) rebuilds the table:** rename the old one, create the partitioned one with a partition for every month the old rows fall in, copy the rows with their ids, continue the identity, drop the old one.
- **Alembic ignores the partitions:** they are made at runtime, not from the models, so `env.py` leaves them out of `alembic check`.

## Consequences

- **Positive:**
  - Retention is a `DROP TABLE` per month, with no bloat.
  - A month's index stays small, and reads of recent attempts touch recent partitions.
- **Negative:**
  - **Queries without `ts`** (by attempt id alone) check every partition's index. At one partition per month, that is a few dozen small index lookups a year, which is fine at this scale. A query plan test guards the stream's own query.
  - **The copy in 0009** holds the old table for its length. Here that's thousands of rows, so seconds. A large production table would instead get a `CHECK` on its range, validated without a long lock, and be attached as one partition with no copy.
- **Not done:**
  - Sub-partitioning or moving old months to cheaper storage. Nothing needs it yet.
