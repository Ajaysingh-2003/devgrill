"""Invariant: the standby survives what broke it. Cut its link while the primary takes orders and
rotates its WAL; with the link back, it must catch up by itself.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only, primary).
Prints {"catch_up_s": seconds from the link's return until the standby has replayed everything
the primary had written by then, or null}.
"""

import json
import os
import random
import time

import httpx
import psycopg

TARGET = os.environ["TARGET"]
PG_DSN = os.environ["PG_DSN"]
STANDBY_DSN = PG_DSN.replace("@postgres-db:", "@postgres-standby:")
PROXY = "http://toxiproxy:8474/proxies/postgres-repl"
WITHIN_S = 45


def behind(lsn: str) -> bool:
    try:
        with psycopg.connect(STANDBY_DSN, autocommit=True, connect_timeout=3) as conn:
            row = conn.execute(
                "SELECT pg_catalog.pg_is_in_recovery(),"
                " pg_catalog.pg_last_wal_replay_lsn() >= %s::pg_catalog.pg_lsn",
                (lsn,),
            ).fetchone()
            return not (row and row[0] and row[1])
    except psycopg.Error:
        return True


httpx.post(PROXY, json={"enabled": False}, timeout=5).raise_for_status()
try:
    with (
        httpx.Client(base_url=TARGET, timeout=10) as client,
        psycopg.connect(PG_DSN, autocommit=True, connect_timeout=5) as primary,
    ):
        for _ in range(3):
            for _ in range(20):
                order = {
                    "user_id": random.randint(1, 2000),
                    "product_id": random.randint(1, 18402),
                    "quantity": 1,
                }
                client.post("/orders", json=order).raise_for_status()
            primary.execute("SELECT pg_catalog.pg_switch_wal()")
            primary.execute("CHECKPOINT")
        lsn = str(primary.execute("SELECT pg_catalog.pg_current_wal_lsn()").fetchone()[0])
finally:
    httpx.post(PROXY, json={"enabled": True}, timeout=5).raise_for_status()

back = time.monotonic()
catch_up = None
while time.monotonic() - back < WITHIN_S:
    if not behind(lsn):
        catch_up = round(time.monotonic() - back, 1)
        break
    time.sleep(1)
print(json.dumps({"catch_up_s": catch_up}))
