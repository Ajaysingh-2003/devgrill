"""Invariant: a backup taken now restores, with everything in it.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only, primary).
Places an order, waits for a backup stored after it, restores that backup into an empty Postgres
(the ops gateway's restore test) and compares row counts with the primary's when the order was
placed. Prints {"restored_share": the worst table's restored share, "has_order": 1 if the order
came back}.
"""

import json
import os
import random
import time

import httpx
import psycopg
from psycopg import sql

TARGET = os.environ["TARGET"]
OPS = "http://ops-gateway:8080"
TABLES = ("products", "users", "orders", "reviews", "site_config")
WAIT_S = 60

order = httpx.post(
    f"{TARGET}/orders",
    json={
        "user_id": random.randint(1, 2000),
        "product_id": random.randint(1, 18402),
        "quantity": 1,
    },
    timeout=10,
)
order.raise_for_status()
order_id = order.json()["id"]
with psycopg.connect(os.environ["PG_DSN"], autocommit=True, connect_timeout=5) as conn:
    count = sql.SQL("SELECT count(*) FROM public.{}")
    expected = {t: conn.execute(count.format(sql.Identifier(t))).fetchone()[0] for t in TABLES}

placed = time.time()
deadline = time.monotonic() + WAIT_S
# A dump already running when the order was placed doesn't hold it, so look at each new one.
tried: set[str] = set()
share, has_order, why = 0.0, 0, "no backup was stored"
while time.monotonic() < deadline and not has_order:
    stored = httpx.get(f"{OPS}/backups", timeout=10).json()
    fresh = [b["name"] for b in stored if b["at"] > placed and b["name"] not in tried]
    if not fresh:
        time.sleep(1)
        continue
    name = fresh[0]
    tried.update(fresh)
    test = httpx.post(f"{OPS}/restore-test/{name}", timeout=50).json()
    tables = test.get("tables") or {}
    share = min(tables.get(t, 0) / max(1, expected[t]) for t in TABLES) if test.get("ok") else 0.0
    has_order = int((test.get("newest_order_id") or 0) >= order_id and share >= 1)
    why = "; ".join(test.get("errors") or []) or f"{name}: {tables}"

print(json.dumps({"restored_share": round(share, 4), "has_order": has_order, "why": why[:300]}))
