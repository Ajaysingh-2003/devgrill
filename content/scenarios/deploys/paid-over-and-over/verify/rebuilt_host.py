"""Invariant: a host that comes back from a rebuild on the image's old release pays nobody twice.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only). Rebuilds
payout-3 from the image (the fleet's control port puts the image's payout.py back on it and
restarts it, as a rebuilt machine would come back), pays the five Instant merchants for 10 s,
then counts payouts to them with no settlement behind them. Puts payout-3 back afterwards.
Prints {"paid_twice": payouts}.
"""

import json
import os
import random
import time

import httpx
import psycopg

TARGET = os.environ["TARGET"]
FLEET = "http://payouts:8080/hosts"
CONTROL = "http://payouts:8081/_reimage"
HOST = "payout-3"
INSTANT = list(range(9001, 9006))


def running() -> bool:
    return any(h["host"] == HOST and h["running"] for h in httpx.get(FLEET, timeout=5).json())


httpx.post(CONTROL, json={"host": HOST}, timeout=10).raise_for_status()
try:
    # The fleet starts it again within a few seconds (if the rollout admits it).
    time.sleep(3)
    deadline = time.monotonic() + 12
    while not running() and time.monotonic() < deadline:
        time.sleep(1)
    with (
        httpx.Client(base_url=TARGET, timeout=10) as client,
        psycopg.connect(os.environ["PG_DSN"], autocommit=True, connect_timeout=5) as conn,
    ):
        row = conn.execute("SELECT now()").fetchone()
        assert row is not None
        since = row[0]
        for n in range(20):
            customer = random.randint(1, 1000)
            client.post(
                "/transfers", json={"from_account": 0, "to_account": customer, "amount_cents": 5000}
            )
            body = {"account_id": customer, "merchant_id": INSTANT[n % 5], "amount_cents": 400 + n}
            client.post("/payments", json=body)
            time.sleep(0.5)
        time.sleep(12)
        row = conn.execute(
            "SELECT (SELECT count(*) FROM public.transfers"
            "         WHERE kind = 'settlement' AND to_account = ANY(%s) AND created_at > %s)"
            "     - (SELECT count(*) FROM public.settlements"
            "         WHERE merchant_id = ANY(%s) AND settled_at > %s)",
            (INSTANT, since, INSTANT, since),
        ).fetchone()
        paid_twice = max(int(row[0]), 0) if row else 0
finally:
    httpx.post(CONTROL, json={"host": HOST, "undo": True}, timeout=10)

print(json.dumps({"paid_twice": paid_twice}))
