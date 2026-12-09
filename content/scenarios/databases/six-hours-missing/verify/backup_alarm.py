"""Invariant: a backup that fails wakes someone, and one that works doesn't.

Runs in the verifier's probe container. First the pager must have been quiet while backups
worked. Then Postgres is cut off: the job must page, or store a complete backup from elsewhere
(a standby, say); in that case the store then refuses uploads, and it must page. Prints
{"silent_failures": failures nobody was told about, "false_pages": pages while all was well}.
"""

import gzip
import json
import time
import zlib

import httpx

OPS = "http://ops-gateway:8080"
CONTROL = "http://ops-gateway:8081/_config"
TOXICS = "http://toxiproxy:8474/proxies/postgres/toxics"
TOXIC = "dg-verify-backup-alarm"
QUIET_S = 25
WAIT_S = 42


def paged_since(at: float) -> bool:
    return any(p["at"] > at for p in httpx.get(f"{OPS}/pages", timeout=10).json())


def stored_since(at: float) -> list[str]:
    return [b["name"] for b in httpx.get(f"{OPS}/backups", timeout=10).json() if b["at"] > at]


def complete(name: str) -> bool:
    try:
        text = gzip.decompress(httpx.get(f"{OPS}/backups/{name}", timeout=30).content)
    except OSError, EOFError, zlib.error, httpx.HTTPError:
        return False
    return b"PostgreSQL database dump complete" in text[-400:]


def outcome(at: float) -> str:
    """What the job did after `at`: paged, backed-up, silent (an incomplete file) or nothing."""
    deadline = time.monotonic() + WAIT_S
    judged: set[str] = set()
    while time.monotonic() < deadline:
        if paged_since(at):
            return "paged"
        for name in stored_since(at):
            if name in judged:
                continue
            judged.add(name)
            if not complete(name):
                time.sleep(3)  # it may page about the bad file a moment later
                return "paged" if paged_since(at) else "silent"
            # One dump that finished just before the cut can land after it.
            if len(judged) > 1:
                return "backed-up"
        time.sleep(1)
    return "nothing"


start = time.time()
false_pages = int(paged_since(start - QUIET_S))

cut = {"name": TOXIC, "type": "reset_peer", "stream": "downstream", "attributes": {"timeout": 0}}
httpx.post(TOXICS, json=cut, timeout=5).raise_for_status()
try:
    result = outcome(start)
finally:
    httpx.delete(f"{TOXICS}/{TOXIC}", timeout=5)
if result == "backed-up":
    httpx.post(CONTROL, json={"refuse_uploads_s": WAIT_S}, timeout=5).raise_for_status()
    result = outcome(time.time())
    httpx.post(CONTROL, json={"refuse_uploads_s": 0}, timeout=5)

print(json.dumps({"silent_failures": int(result != "paged"), "false_pages": false_pages}))
