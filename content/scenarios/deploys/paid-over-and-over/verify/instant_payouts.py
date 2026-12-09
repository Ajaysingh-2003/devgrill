"""Invariant: Instant payouts reach their merchants within seconds, and only once.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only). Pays the
five launch merchants (9001 to 9005) 20 times, then reads the books. A sale whose settlement
wasn't paid, with a transfer, within 3 s of capture is late; a payout to those merchants with no
settlement behind it is paid twice. Prints {"late": sales, "paid_twice": payouts}.
"""

import json
import os
import random
import time

import httpx
import psycopg

TARGET = os.environ["TARGET"]
INSTANT = list(range(9001, 9006))
SALES = 20
WITHIN_S = 3


def pay(client: httpx.Client, merchant: int, cents: int) -> None:
    customer = random.randint(1, 1000)
    client.post(
        "/transfers", json={"from_account": 0, "to_account": customer, "amount_cents": 5000}
    )
    body = {"account_id": customer, "merchant_id": merchant, "amount_cents": cents}
    client.post("/payments", json=body).raise_for_status()


with (
    httpx.Client(base_url=TARGET, timeout=10) as client,
    psycopg.connect(os.environ["PG_DSN"], autocommit=True, connect_timeout=5) as conn,
):
    row = conn.execute("SELECT now()").fetchone()
    assert row is not None
    since = row[0]
    for n in range(SALES):
        pay(client, INSTANT[n % len(INSTANT)], 300 + n)
        time.sleep(0.25)
    time.sleep(WITHIN_S + 2)
    row = conn.execute(
        "SELECT count(*) FROM public.settlements"
        " WHERE merchant_id = ANY(%s) AND created_at > %s"
        "   AND created_at < now() - make_interval(secs => %s)"
        "   AND (settled_at IS NULL OR transfer_id IS NULL"
        "        OR settled_at > created_at + make_interval(secs => %s))",
        (INSTANT, since, WITHIN_S, WITHIN_S),
    ).fetchone()
    late = int(row[0]) if row else SALES
    time.sleep(6)
    row = conn.execute(
        "SELECT (SELECT count(*) FROM public.transfers"
        "         WHERE kind = 'settlement' AND to_account = ANY(%s) AND created_at > %s)"
        "     - (SELECT count(*) FROM public.settlements"
        "         WHERE merchant_id = ANY(%s) AND settled_at > %s)",
        (INSTANT, since, INSTANT, since),
    ).fetchone()
    paid_twice = max(int(row[0]), 0) if row else 0

print(json.dumps({"late": late, "paid_twice": paid_twice}))
