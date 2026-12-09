"""Invariant: a bulk cart doesn't hold the API.

Runs in the verifier's probe container with TARGET (the API). Saves three bulk carts nobody has
sent before (40 lines each: the long, quote-and-digit-heavy JSON that made a backtracking rule
explode) and times each. Prints {"slowest_ms": the slowest, or null if one took over 3 s}.
"""

import json
import os
import random
import time

import httpx

TARGET = os.environ["TARGET"]
TIMEOUT_S = 3


def cart() -> dict:
    return {
        "user_id": random.randint(1, 2000),
        "items": [
            {
                "product_id": random.randint(1, 18402),
                "quantity": random.randint(2, 30),
                "size": random.choice(["UK 8", "UK 9", "M", "L"]),
                "colour": random.choice(["slate", "sand", "rust", "chalk"]),
            }
            for _ in range(40)
        ],
    }


slowest: float | None = 0.0
with httpx.Client(base_url=TARGET, timeout=TIMEOUT_S) as client:
    for _ in range(3):
        started = time.monotonic()
        try:
            client.post("/carts", json=cart()).raise_for_status()
        except httpx.TimeoutException:
            slowest = None
            break
        slowest = max(slowest, (time.monotonic() - started) * 1000)

print(json.dumps({"slowest_ms": None if slowest is None else round(slowest, 1)}))
