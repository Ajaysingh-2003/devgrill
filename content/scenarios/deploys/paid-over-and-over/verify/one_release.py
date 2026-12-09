"""Invariant: every payout host runs the same release, and every one is running.

Runs in the verifier's probe container. Asks the fleet (payouts:8080/hosts, what each host's own
copy of payout.py says) for up to 10 s, as a host may be between restarts. Prints
{"releases": distinct releases on the eight hosts, "stopped": hosts not running}.
"""

import json
import time

import httpx

deadline = time.monotonic() + 10
while True:
    hosts = httpx.get("http://payouts:8080/hosts", timeout=5).json()
    releases = len({h["release"] for h in hosts})
    stopped = sum(not h["running"] for h in hosts)
    if (releases < 2 and stopped == 0) or time.monotonic() > deadline:
        break
    time.sleep(1)

print(json.dumps({"releases": releases, "stopped": stopped}))
