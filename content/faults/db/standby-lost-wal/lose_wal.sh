#!/bin/sh
# The standby's link is cut; the last six hours' orders are placed; the primary rotates its WAL
# and keeps none of it for the standby. Then the link comes back, too late.
set -eu
q() { psql -v ON_ERROR_STOP=1 -U postgres -d shopkart -Atqc "$1" > /dev/null; }
link() {
  wget -q -O /dev/null --post-data "{\"enabled\": $1}" http://toxiproxy:8474/proxies/postgres-repl
}

link false
q "SELECT pg_terminate_backend(pid) FROM pg_stat_replication"
q "INSERT INTO orders (user_id, product_id, quantity, total_cents, status, created_at, updated_at)
   SELECT 1 + (g * 7919) % 2000, p.id, 1 + g % 3, p.price_cents * (1 + g % 3), 'paid',
          now() - (g * 14 || ' seconds')::interval, now() - (g * 14 || ' seconds')::interval
   FROM generate_series(1500, 1, -1) AS g
   JOIN products p ON p.id = 1 + (g::bigint * 104729) % 18402"
for _ in 1 2 3; do
  q "SELECT pg_switch_wal()"
  q "CHECKPOINT"
done
link true
