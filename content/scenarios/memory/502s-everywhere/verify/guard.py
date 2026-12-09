"""Invariant: the next slow rule can't pin a worker.

Runs in the verifier's probe container with TARGET (the API). Reads the filter's settings from
/waf/status: rule matching must run with a per-match time limit (the guard a refactor removed),
so any rule, today's or the next one pushed, gives up instead of holding a worker. Prints
{"match_timeout_ms": the limit, or 0 for none}.
"""

import json
import os

import httpx

TARGET = os.environ["TARGET"]
status = httpx.get(f"{TARGET}/waf/status", timeout=5).json()
limit = (status.get("match_timeout_ms") or 0) if status.get("enabled") else 0
print(json.dumps({"match_timeout_ms": limit}))
