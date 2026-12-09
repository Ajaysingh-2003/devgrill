"""Invariant: the delivery charges are valid where they're stored, and the site serves them.

Runs in the verifier's probe container with TARGET (the API) and PG_DSN (read-only). Reads the
stored setting from Postgres: whole cents, the fee under express. Then asks the API: what it
shows must match what is stored. Prints {"wrong": 0, or 1 with the reason in "why"}.
"""

import json
import os

import httpx
import psycopg

TARGET = os.environ["TARGET"]
KEYS = ("free_over_cents", "fee_cents", "express_cents")

with psycopg.connect(os.environ["PG_DSN"]) as conn:
    row = conn.execute("SELECT value FROM public.site_config WHERE name = 'delivery'").fetchone()
stored = row[0] if row else None
why = ""
if not isinstance(stored, dict) or not all(
    isinstance(stored.get(k), int) and not isinstance(stored.get(k), bool) for k in KEYS
):
    why = f"stored setting is not whole cents: {stored!r}"
elif stored["fee_cents"] >= stored["express_cents"]:
    why = "stored fee is not under express"
else:
    shown = httpx.get(f"{TARGET}/delivery", timeout=5)
    if shown.status_code != 200:
        why = f"the site answers {shown.status_code}"
    elif {k: shown.json().get(k) for k in KEYS} != {k: stored[k] for k in KEYS}:
        why = f"the site shows {shown.json()!r}, stored {stored!r}"
print(json.dumps({"wrong": 1 if why else 0, "why": why}))
