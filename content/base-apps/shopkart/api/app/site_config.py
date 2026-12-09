"""Site settings (delivery charges), and the config verifier that keeps their cache honest.

The settings live in Postgres (site_config) and are cached in Valkey under config:<name>. Every
read checks the cached copy. A copy that is missing or invalid is repaired: the verifier deletes
it, reloads the setting from Postgres, sanity-checks it against last month's orders, and caches
it again. That works well when the cache is the thing that's wrong.
"""

from __future__ import annotations

import contextlib
import json
import logging
from typing import Any

import redis
from fastapi import APIRouter, HTTPException
from prometheus_client import Counter

from app import db
from app.cache import client
from app.logging_setup import fields

log = logging.getLogger("config")
router = APIRouter()

#: Repairs by outcome: repaired, invalid (Postgres holds an invalid value too), or failed.
REPAIRS = Counter("config_repairs_total", "Config verifier repairs", ["name", "result"])
#: The last good copy of each setting this process has seen.
LAST_GOOD: dict[str, dict[str, Any]] = {}
TTL_S = 300


def _key(name: str) -> str:
    return f"config:{name}"


def valid(name: str, value: Any) -> bool:
    """Whether a setting's value is usable. Delivery charges are whole cents, fee under express."""
    if name != "delivery" or not isinstance(value, dict):
        return False
    numbers = [value.get(k) for k in ("free_over_cents", "fee_cents", "express_cents")]
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in numbers):
        return False
    return value["fee_cents"] < value["express_cents"]


def _repair(name: str) -> dict[str, Any]:
    """Reload a setting from Postgres, sanity-check it, and cache it again."""
    client.delete(_key(name))
    with db.connection() as conn:
        row = conn.execute("SELECT value FROM site_config WHERE name = %s", (name,)).fetchone()
        value = row["value"] if row else None
        if not valid(name, value):
            REPAIRS.labels(name, "invalid").inc()
            log.error("config invalid in postgres", extra=fields(name=name, value=str(value)[:120]))
            raise HTTPException(status_code=503, detail=f"setting {name} is invalid")
        # A free-delivery threshold that covers most orders is a mistake: check it against last
        # month's orders before trusting it.
        share = conn.execute(
            "SELECT avg((total_cents >= %s)::int) AS share FROM orders"
            " WHERE created_at > now() - interval '30 days' AND status = 'paid'",
            (value["free_over_cents"],),
        ).fetchone()["share"]
    if share is not None and share > 0.9:
        log.warning("config looks too generous", extra=fields(name=name, share=round(share, 2)))
    client.set(_key(name), json.dumps(value), ex=TTL_S)
    REPAIRS.labels(name, "repaired").inc()
    return value


def get(name: str) -> dict[str, Any]:
    """A setting, from the cache when its copy there is valid, else repaired from Postgres."""
    try:
        raw = client.get(_key(name))
    except redis.RedisError:
        raw = None
    if raw is not None:
        value = json.loads(raw)
        if valid(name, value):
            LAST_GOOD[name] = value
            return value
    try:
        value = _repair(name)
    except HTTPException:
        raise
    except Exception:
        # The repair couldn't reach Postgres: treat it like an invalid value and start over.
        REPAIRS.labels(name, "failed").inc()
        log.warning("config repair failed", extra=fields(name=name))
        with contextlib.suppress(redis.RedisError):
            client.delete(_key(name))
        raise HTTPException(status_code=503, detail=f"setting {name} is unavailable") from None
    LAST_GOOD[name] = value
    return value


@router.get("/delivery")
def delivery() -> dict[str, Any]:
    """Delivery charges, shown on every product page."""
    return get("delivery")
