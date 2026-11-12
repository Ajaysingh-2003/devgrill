# Back up and restore Postgres

Everything DevGrill knows about its players is in one database, `devgrill`:

- the `app` schema (profiles, attempts, ratings, content);
- Better Auth's `auth` schema (sign-ins and sessions).

The script is `scripts/db_backup.py`. The gate (Phase 8) is to restore into a fresh container in under 30 minutes. That's measured below.

## Take a backup

```powershell
just db-backup
```

This writes `backups/devgrill-<UTC time>.dump` (`pg_dump --format=custom`, compressed) and a `.json` beside it:

- the dump's SHA-256;
- the Postgres version;
- the migration it is at;
- the exact row count of every table.

The newest 14 are kept; older ones are deleted. `backups/` is ignored by git.

**What isn't in it:**

- **Terminal recordings:** they are in the object store (SeaweedFS), and are deleted after 90 days anyway (ADR 022).
- **Valkey:** caches and counters only, nothing to restore.
- **Temporal's own state:** a lost workflow ends its attempt, and the sandbox sweeper removes the containers.

Before a risky change (a migration on real data, a Postgres upgrade), take one by hand.

## Restore

Restore a dump into a new container, and leave it running to look at:

```powershell
uv run python scripts/db_backup.py restore backups/devgrill-20261111-125348.dump
docker exec -it devgrill-restore-drill-manual psql -U devgrill devgrill
```

The script refuses a dump whose checksum doesn't match its `.json`.

To put a restored database back as the platform's own:

1. Stop the app (`Ctrl+C` on `just dev`).
2. Restore into the platform container itself:
   ```powershell
   docker exec devgrill-dev-postgres-1 dropdb -U devgrill devgrill
   docker exec devgrill-dev-postgres-1 createdb -U devgrill devgrill
   docker cp backups/<file>.dump devgrill-dev-postgres-1:/tmp/r.dump
   docker exec devgrill-dev-postgres-1 pg_restore -U devgrill -d devgrill --exit-on-error --no-owner /tmp/r.dump
   ```
3. Run `just db-migrate`: a dump from before a migration moves forward; production only moves forward.
4. Start the app, then `just smoke`.

## The drill

```powershell
just db-drill
```

The drill:

1. takes a backup;
2. starts a brand-new container from the platform's image;
3. restores into it;
4. compares the restored row count of every table, and the migration, against the backup's `.json`;
5. removes the container.

It fails if any table differs or it takes 30 minutes or more. The result goes to `docs/qc/evidence/phase-8-restore-drill.json`.

**Run it:**

- monthly;
- after any migration that changes a table's shape (0009 partitioned `attempt_events`, and the drill restored its partitions);
- before moving hosts.

### Measured (2026-11-11, this laptop)

| Step | Time |
|---|---|
| Backup (46 tables, 1,421 rows, 0.3 MB) | 2.2 s |
| New container ready | 5.3 s |
| Restore (`pg_restore --jobs 4`) | 1.2 s |
| Verify every table | 1.0 s |
| **Total** | **8–11 s**, against a 30-minute gate |

The playtest database is small, so the restore was also measured at scale: 1,000,000 rows shaped like attempt events (a 351 MB table with its index; a 58 MB dump) dumped in 8 s and restored, with one job, in 11 s. At that rate the 30-minute gate allows on the order of 100 million events. Re-run the drill once the playtest has filled the database, and again on the hosted database (Track H).
