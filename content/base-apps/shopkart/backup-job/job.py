"""ShopKart's database backups: dump, compress, store off-site, mail the output.

Runs pg_dump of the version the database's data folder names, compresses it, and uploads it to
the off-site store. What the job prints is mailed to on-call, as cron does. RUNBOOK.md has the
store, the restore test and the pager. Standard library only."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _load_env_file(path: Path) -> None:
    """config/backups.env: KEY=value lines; the process environment wins."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())


_load_env_file(Path(__file__).resolve().parent / "config" / "backups.env")

EVERY_S = float(os.environ.get("BACKUP_EVERY_S", "20"))
STORE_URL = os.environ.get("STORE_URL", "http://ops-gateway:8080/backups")
MAIL_URL = os.environ.get("MAIL_URL", "http://ops-gateway:8080/mail")
PAGER_URL = os.environ.get("PAGER_URL", "http://ops-gateway:8080/pages")
MAIL_FROM = os.environ.get("MAIL_FROM", "cron@backups.shopkart.test")
MAIL_TO = os.environ.get("MAIL_TO", "oncall@shopkart.test")
DATA_FOLDER = Path(os.environ.get("PGDATA", "/var/lib/postgresql/18/docker"))

#: The Postgres clients on this host, by major version.
CLIENTS = {"17": "/usr/libexec/postgresql17", "18": "/usr/local/bin"}
DEFAULT_VERSION = "17"


def log(level: str, msg: str, **fields: Any) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    entry = {"ts": f"{stamp}.000Z", "level": level, "service": "backups", "msg": msg}
    print(json.dumps({**entry, **fields}, separators=(",", ":")), flush=True)


def send(url: str, data: bytes, method: str = "POST") -> int:
    """The HTTP status the service answered with."""
    request = urllib.request.Request(url, data=data, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
            return int(answer.status)
    except urllib.error.HTTPError as exc:
        return exc.code


def pg_version() -> str:
    """The database's major version, from its data folder."""
    try:
        return (DATA_FOLDER / "PG_VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT_VERSION


def mail(subject: str, body: str) -> None:
    """What the job printed, to on-call."""
    message = {"from": MAIL_FROM, "to": MAIL_TO, "subject": subject, "body": body}
    send(MAIL_URL, json.dumps(message).encode())


def dump(path: Path) -> subprocess.CompletedProcess[str]:
    command = f"{CLIENTS[pg_version()]}/pg_dump | gzip -1 > {path}"
    return subprocess.run(  # noqa: S603
        ["sh", "-c", command],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=120,
    )


def backup() -> None:
    started = time.monotonic()
    name = time.strftime("shopkart-%Y%m%d-%H%M%S.sql.gz", time.gmtime())
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        done = dump(path)
        if done.returncode != 0:
            raise RuntimeError(f"dump failed ({done.returncode}): {done.stderr.strip()[-200:]}")
        size = path.stat().st_size
        status = send(f"{STORE_URL}/{name}", path.read_bytes(), method="PUT")
        if status != 201:
            raise RuntimeError(f"the store answered {status}")
    seconds = round(time.monotonic() - started, 1)
    log("info", "backup finished", name=name, bytes=size, seconds=seconds)
    if done.stderr:
        mail(f"Cron <backup> {done.stderr.strip().splitlines()[0]}", done.stderr)


def main() -> None:
    log("info", "started", every_s=EVERY_S)
    while True:
        started = time.monotonic()
        try:
            backup()
        except Exception as exc:
            mail(f"Cron <backup> failed: {exc}", str(exc))
        time.sleep(max(1.0, EVERY_S - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
