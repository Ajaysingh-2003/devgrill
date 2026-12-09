"""Rollout: copies this release to the payout hosts.

The fleet runs `python3 rollout.py` at every deploy, before it starts the hosts: it copies
payout.py to each host listed in HOSTS (config/fleet.env). Before the fleet starts (or
restarts) a host it asks `python3 rollout.py --admit HOST`: exit 0 lets the host start.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOSTS_DIR = Path("/srv/hosts")
FILES = ["payout.py"]


def log(level: str, msg: str, **fields: object) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = {"ts": stamp, "level": level, "service": "payouts", "msg": msg, **fields}
    print(json.dumps(line, separators=(",", ":")), flush=True)


def config() -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in (HERE / "config" / "fleet.env").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip()
    return values


def roll_out() -> int:
    hosts = [h.strip() for h in config().get("HOSTS", "").split(",") if h.strip()]
    copied = []
    for host in hosts:
        try:
            for name in FILES:
                shutil.copy2(HERE / name, HOSTS_DIR / host / name)
            copied.append(host)
        except OSError as exc:
            log("warning", "copy failed", host=host, error=str(exc))
    log("info", "rollout done", hosts=copied)
    return 0


def admit(host: str) -> int:
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--admit":
        sys.exit(admit(sys.argv[2]))
    sys.exit(roll_out())
