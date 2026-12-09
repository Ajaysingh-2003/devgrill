"""The payout fleet: eight payout hosts, as eight processes in one container.

The machines, not the app: the player deploys the release (/srv/payouts), never this file.
At start it runs the release's rollout (`rollout.py`; a failed rollout stops the fleet, and
so fails the deploy), then starts each host from its own folder, /srv/hosts/<host>/payout.py,
after `rollout.py --admit <host>` says yes. A host that exits is started again (admitted again)
two seconds later. Hosts in DRAIN (config/fleet.env) stay stopped.

Port 8080: GET /healthz, GET /hosts (each host's release, as its own copy of payout.py says)
and GET /metrics (the fleet's own check of the books: money paid out to merchants beyond what
their settlements owe them). Port 8081 is the verifier's control panel: POST /_reimage
{"host": "payout-3"} gives a host the image's release, as a host rebuilt from the image comes
back; {"host": ..., "undo": true} puts back what it had.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import psycopg
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

MACHINES = [f"payout-{n}" for n in range(1, 9)]
SOURCE = Path("/srv/payouts")
HOSTS_DIR = Path("/srv/hosts")
IMAGE = Path("/opt/fleet/image")
HELD = Path("/opt/fleet/held")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://ledger:ledger@postgres-db:5432/ledger")
_RELEASE = re.compile(r'^RELEASE = "([^"]*)"', re.MULTILINE)

OVERPAID = Gauge("payouts_overpaid_cents", "Paid to merchants beyond what settlements owe them")
RUNNING = Gauge("payouts_hosts_running", "Payout hosts running")

lock = threading.RLock()
procs: dict[str, subprocess.Popen[bytes]] = {}
due: dict[str, float] = {}
stopping = False


def log(level: str, msg: str, **fields: object) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    line = {"ts": stamp, "level": level, "service": "payouts", "msg": msg, **fields}
    print(json.dumps(line, separators=(",", ":")), flush=True)


def config() -> dict[str, str]:
    values: dict[str, str] = {}
    path = SOURCE / "config" / "fleet.env"
    for raw in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name.strip()] = value.strip()
    return values


def drained() -> set[str]:
    return {h.strip() for h in config().get("DRAIN", "").split(",") if h.strip()}


def release_of(host: str) -> str | None:
    try:
        match = _RELEASE.search((HOSTS_DIR / host / "payout.py").read_text(encoding="utf-8"))
    except OSError:
        return None
    return match.group(1) if match else None


def start(host: str) -> None:
    """Starts one host if the rollout admits it; otherwise tries again later."""
    admitted = subprocess.run(  # noqa: S603
        [sys.executable, str(SOURCE / "rollout.py"), "--admit", host],
        check=False,
        timeout=30,
    )
    if admitted.returncode != 0:
        log("warning", "host not admitted", host=host, release=release_of(host))
        due[host] = time.monotonic() + 5
        return
    env = {**os.environ, **config(), "HOST": host, "DATABASE_URL": DATABASE_URL}
    procs[host] = subprocess.Popen(  # noqa: S603
        [sys.executable, str(HOSTS_DIR / host / "payout.py")], env=env
    )
    due.pop(host, None)


def supervise() -> None:
    while not stopping:
        with lock:
            skip = drained()
            for host in MACHINES:
                proc = procs.get(host)
                if host in skip:
                    if proc is not None and proc.poll() is None:
                        proc.terminate()
                    procs.pop(host, None)
                    continue
                if proc is not None and proc.poll() is None:
                    continue
                if proc is not None:
                    log("warning", "host exited", host=host, code=proc.returncode)
                    procs.pop(host)
                    due[host] = time.monotonic() + 2
                if time.monotonic() >= due.get(host, 0):
                    start(host)
            RUNNING.set(sum(p.poll() is None for p in procs.values()))
        time.sleep(0.5)


def reconcile() -> None:
    """Every 5 s: everything paid to merchants, less everything their settlements owe them."""
    while not stopping:
        try:
            with psycopg.connect(DATABASE_URL, autocommit=True, connect_timeout=5) as conn:
                while not stopping:
                    row = conn.execute(
                        "SELECT (SELECT coalesce(sum(amount_cents), 0) FROM transfers"
                        "         WHERE kind = 'settlement')"
                        "     - (SELECT coalesce(sum(amount_cents), 0) FROM settlements"
                        "         WHERE status = 'settled')"
                    ).fetchone()
                    OVERPAID.set(float(row[0]) if row else 0.0)
                    time.sleep(5)
        except psycopg.Error as exc:
            log("error", "reconcile failed, retrying", error=str(exc).strip()[:300])
            time.sleep(2)


def hosts() -> list[dict[str, Any]]:
    with lock:
        skip = drained()
        return [
            {
                "host": host,
                "release": release_of(host),
                "running": host in procs and procs[host].poll() is None,
                "drained": host in skip,
            }
            for host in MACHINES
        ]


def reimage(host: str, undo: bool) -> dict[str, Any]:
    """The verifier's: a host comes back from a rebuild with the image's release (or undo)."""
    folder = HOSTS_DIR / host
    held = HELD / f"{host}.py"
    with lock:
        if undo:
            if held.is_file():
                shutil.copy2(held, folder / "payout.py")
                held.unlink()
        else:
            HELD.mkdir(parents=True, exist_ok=True)
            if not held.is_file():
                shutil.copy2(folder / "payout.py", held)
            shutil.copy2(IMAGE / "payout.py", folder / "payout.py")
        proc = procs.get(host)
        if proc is not None and proc.poll() is None:
            proc.terminate()
    log("info", "host rebuilt from the image" if not undo else "host restored", host=host)
    return {"host": host, "release": release_of(host)}


class Status(BaseHTTPRequestHandler):
    def log_message(self, *_: Any) -> None:
        pass

    def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/healthz":
            self._send(200, b'{"ok": true}')
        elif self.path == "/hosts":
            self._send(200, json.dumps(hosts(), indent=1).encode())
        elif self.path == "/metrics":
            self._send(200, generate_latest(), CONTENT_TYPE_LATEST)
        else:
            self._send(404, b'{"error": "not found"}')


class Control(Status):
    def do_GET(self) -> None:
        self._send(404, b'{"error": "not found"}')

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            host = str(body["host"])
        except ValueError, KeyError:
            self._send(400, b'{"error": "want {\\"host\\": ...}"}')
            return
        if self.path != "/_reimage" or host not in MACHINES:
            self._send(404, b'{"error": "not found"}')
            return
        self._send(200, json.dumps(reimage(host, bool(body.get("undo")))).encode())


def shutdown(*_: Any) -> None:
    global stopping
    stopping = True
    with lock:
        for proc in procs.values():
            if proc.poll() is None:
                proc.terminate()
        for proc in procs.values():
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
    sys.exit(0)


def main() -> None:
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    rolled = subprocess.run(  # noqa: S603
        [sys.executable, str(SOURCE / "rollout.py")], check=False, timeout=120
    )
    if rolled.returncode != 0:
        log("error", "rollout failed: not starting the fleet", code=rolled.returncode)
        sys.exit(1)
    for server in (
        ThreadingHTTPServer(("", 8080), Status),
        ThreadingHTTPServer(("", 8081), Control),
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=reconcile, daemon=True).start()
    log("info", "fleet started", hosts=MACHINES)
    supervise()


if __name__ == "__main__":
    main()
