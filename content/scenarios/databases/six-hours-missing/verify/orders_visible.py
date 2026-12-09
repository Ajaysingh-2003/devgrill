"""Invariant: every recent order is there for the shopper who placed it.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only, primary).
Picks 40 orders from the last six hours, opens each one's page, and checks it is the order the
primary holds. Prints {"missing": orders their shopper can't see}.
"""

import json
import os

import httpx
import psycopg

TARGET = os.environ["TARGET"]

with psycopg.connect(os.environ["PG_DSN"], autocommit=True, connect_timeout=5) as conn:
    orders = conn.execute(
        "SELECT id, user_id, total_cents FROM public.orders"
        " WHERE created_at > now() - interval '6 hours' ORDER BY random() LIMIT 40"
    ).fetchall()

missing = 0
with httpx.Client(base_url=TARGET, timeout=10) as client:
    for order_id, user_id, total in orders:
        page = client.get(f"/users/{user_id}/orders/{order_id}")
        if page.status_code != 200 or page.json().get("total_cents") != total:
            missing += 1

# Deleting the orders doesn't make them visible.
print(json.dumps({"missing": missing if len(orders) == 40 else None}))
