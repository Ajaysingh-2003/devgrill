"""The request filter: a small WAF in front of every route.

Each request's target (path and query) and body are checked against the rules in
config/waf-rules.json. A rule in `block` mode answers 403 when it matches; one in `simulate`
mode only logs that it would have. Either way the rule runs on every request: simulating a
rule costs exactly as much CPU as enforcing it.

Settings (config/app.env):
  WAF                   on, or off to switch the whole filter off at once
  WAF_MATCH_TIMEOUT_MS  per-match time limit. Above 0, rules run on the guarded engine (the
                        `regex` package), which gives up on a match that takes longer and skips
                        that rule for the request. 0 means no limit: Python's built-in `re`, a
                        little faster, but a slow rule holds the worker for as long as it takes.

Matching runs on the worker's event loop, so while one match runs, that worker serves nothing.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import regex

from app import settings
from app.logging_setup import fields

log = logging.getLogger("waf")

RULES_FILE = Path(__file__).resolve().parent.parent / "config" / "waf-rules.json"
#: Only this much of a body is inspected.
MAX_BODY_BYTES = 64 * 1024
#: A match slower than this is logged, with the rule and the route.
SLOW_MATCH_S = 0.2


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    description: str
    mode: str
    pattern: Any


def _load() -> list[Rule]:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8")) if RULES_FILE.is_file() else {}
    engine: Any = regex if settings.WAF_MATCH_TIMEOUT_MS > 0 else re
    return [
        Rule(
            id=str(r["id"]),
            description=str(r.get("description", "")),
            mode=str(r.get("mode", "block")),
            pattern=engine.compile(r["pattern"]),
        )
        for r in data.get("rules", [])
        if r.get("mode", "block") in ("block", "simulate")
    ]


RULES = _load()


def status() -> dict[str, Any]:
    """What the filter is running, for /waf/status."""
    return {
        "enabled": settings.WAF_ENABLED,
        "engine": "guarded" if settings.WAF_MATCH_TIMEOUT_MS > 0 else "re",
        "match_timeout_ms": settings.WAF_MATCH_TIMEOUT_MS,
        "rules": [{"id": r.id, "mode": r.mode, "description": r.description} for r in RULES],
    }


def _search(rule: Rule, text: str) -> bool | None:
    """Whether the rule matches (None: it ran out of time and was skipped)."""
    if settings.WAF_MATCH_TIMEOUT_MS > 0:
        try:
            limit_s = settings.WAF_MATCH_TIMEOUT_MS / 1000
            return rule.pattern.search(text, timeout=limit_s) is not None
        except TimeoutError:
            return None
    return rule.pattern.search(text) is not None


def inspect(method: str, route: str, target: str, body: bytes) -> Rule | None:
    """The first block rule that matches this request, or None to let it through."""
    if not settings.WAF_ENABLED or not RULES:
        return None
    text = target if not body else f"{target}\n{body[:MAX_BODY_BYTES].decode('utf-8', 'replace')}"
    for rule in RULES:
        started = time.perf_counter()
        hit = _search(rule, text)
        took = time.perf_counter() - started
        if hit is None:
            log.warning(
                "waf rule gave up",
                extra=fields(rule=rule.id, method=method, route=route, ms=round(took * 1000)),
            )
            continue
        if took > SLOW_MATCH_S:
            log.warning(
                "waf rule slow",
                extra=fields(
                    rule=rule.id, method=method, route=route, ms=round(took * 1000), bytes=len(text)
                ),
            )
        if hit and rule.mode == "block":
            log.info("waf blocked", extra=fields(rule=rule.id, method=method, route=route))
            return rule
        if hit:
            log.info(
                "waf would block (simulate)",
                extra=fields(rule=rule.id, method=method, route=route),
            )
    return None
