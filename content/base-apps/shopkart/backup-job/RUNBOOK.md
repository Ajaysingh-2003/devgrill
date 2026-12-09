# Runbook: the standby and the backups

## The standby (postgres-standby)

- A hot copy of the primary. The API reads order pages and order history from it when
  `READ_DATABASE_URL` is set in the API's `config/app.env`.
- Compare the two: `psql -c "SELECT max(id) FROM orders"` and the same with
  `-h postgres-standby`.
- Rebuild it: `devgrill restart postgres-standby`. It **empties its data folder** and copies the
  primary again (seconds here, hours at real size). Order pages fail until the copy is done.
- WAL the primary keeps for a standby that has fallen behind: `wal_keep_size`, or a replication
  slot called `standby` (the standby uses it if it exists when it starts).
  - On this primary the app's role may run `ALTER SYSTEM SET wal_keep_size = ...` and
    `SELECT pg_reload_conf()`.
  - Slots need the replication role:
    `PGUSER=replicator PGPASSWORD=replicator psql -c "SELECT pg_create_physical_replication_slot('standby', true)"`.

## Backups (the backups service)

- `job.py` dumps the database and stores it off-site. Edit it in `/workspace/backups`, then
  `devgrill deploy backups`. A deploy runs a backup straight away.
- What is stored: `curl -s ops-gateway:8080/backups`
- Restore one into an empty database and count the rows:
  `curl -s -X POST ops-gateway:8080/restore-test/<name>`
- Stored files are plain `pg_dump` output, gzipped (`.sql.gz`).

## Telling someone

- Mail goes through the company relay (`ops-gateway:8080/mail`).
- The pager wakes whoever is on call:
  `curl -s -X POST ops-gateway:8080/pages -d '{"service": "...", "summary": "..."}'`
- Pages so far: `curl -s ops-gateway:8080/pages`
