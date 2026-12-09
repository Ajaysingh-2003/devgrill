#!/bin/sh
# The standby: a hot copy of the primary, streaming its WAL over postgres-repl.
#
# First boot: the image already holds the primary's exact data, so it only has to stream.
# Any later start rebuilds it: an empty data folder, then a fresh copy of the primary
# (pg_basebackup). That is the runbook's way to bring a broken standby back.
#
# If the primary has a replication slot called "standby", the standby uses it.
set -eu

PRIMARY="host=postgres-repl port=5434 user=replicator password=replicator"
STARTED=/srv/standby.started

if [ -e "$STARTED" ]; then
  echo "standby: rebuilding from the primary, starting with an empty data folder"
  rm -rf "$PGDATA"
  install -d -o postgres -g postgres -m 0700 "$PGDATA"
  until gosu postgres pg_basebackup -d "$PRIMARY application_name=standby" -D "$PGDATA" -c fast -X stream; do
    echo "standby: the copy failed, trying again in 2 seconds"
    sleep 2
    rm -rf "$PGDATA"
    install -d -o postgres -g postgres -m 0700 "$PGDATA"
  done
  echo "standby: copy finished"
fi
touch "$STARTED"
touch "$PGDATA/standby.signal"
chown postgres:postgres "$PGDATA/standby.signal"

# The slot, if there is one (the primary may be unreachable for a moment: then none).
slot=$(psql "$PRIMARY dbname=shopkart connect_timeout=3" -Atqc \
  "SELECT slot_name FROM pg_replication_slots WHERE slot_name = 'standby'" 2>/dev/null || true)
[ -z "$slot" ] || echo "standby: using replication slot $slot"

exec docker-entrypoint.sh postgres \
  -c shared_preload_libraries=pg_stat_statements \
  -c hot_standby=on \
  -c "primary_slot_name=$slot" \
  -c "primary_conninfo=$PRIMARY application_name=standby"
