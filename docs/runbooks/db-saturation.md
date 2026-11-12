# Database saturation

**Dashboard:** "DevGrill: platform health", *Database connections*:

- orange above 60, red above 85 (of `max_connections` 100);
- *waiting on locks* above 0 for minutes;
- *longest query* over 30 s.

**What players see:** slow pages, 503s ("The service is busy"), and attempts that fail to start because a step couldn't write.

## First five minutes

1. **Who holds the connections?**
   ```sql
   SELECT application_name, client_addr, state, count(*)
   FROM pg_stat_activity WHERE datname = 'devgrill'
   GROUP BY 1, 2, 3 ORDER BY 4 DESC;
   ```
   Run it from `docker compose -f infra/compose/docker-compose.prod-local.yml exec postgres psql -U devgrill devgrill`.
2. **What's slow or blocked?**
   ```sql
   SELECT pid, now() - query_start AS running, wait_event_type, state, left(query, 120)
   FROM pg_stat_activity WHERE datname = 'devgrill' AND state <> 'idle'
   ORDER BY running DESC LIMIT 10;
   ```

## Causes and fixes

| What you find | Fix |
|---|---|
| Many `idle in transaction` from one service | A request holds a transaction across slow work (a model call, Docker). Restart that service to free them, then find the code path. The API commits before every model call |
| A long query, others waiting on its lock | `SELECT pg_cancel_backend(<pid>);` (`pg_terminate_backend` if that doesn't work). A migration taking a lock is the usual suspect (docs/runbooks/safe-migrations.md: `lock_timeout`) |
| Connections near the cap with real load | Each service has its own pool (SQLAlchemy defaults; Better Auth 10). Lower `SANDBOX_MAX_LIVE` to shed load first. Raising `max_connections` is a last resort and needs a Postgres restart |
| The database growing fast | `attempt_events` is the big one: check that the daily maintenance job ran (`maintenance-daily` in the Temporal UI), since it drops months past retention (ADR 021, ADR 022) |

## Afterwards

If the database was touched by hand, take a backup (`just db-backup`) and note what changed and why.
