"""Local capacity test (PLAN Phase 8 task 7; docs/qc/phase-8-capacity.md).

  uv run python scripts/capacity.py [--max 20] [--vus 50] [--duration 2m]

On the production-shaped stack (`just prod-up`), restarted with
docker-compose.prod-local.capacity.yml (no fleet cap, no AI spend, the API on 127.0.0.1:18000):

1. Ramp: start one drill session at a time (a guest each, its own address), each with its
   drill's own traffic running, until a start fails, a start takes over 120 s, Docker's memory
   passes 90%, or --max. Every step records time to active and memory.
2. Load: with every session still live, k6 (in Docker, on the stack's network) plays --vus
   players against the API for --duration: reads p95 < 150 ms, writes p95 < 400 ms (PLAN §13).
3. Everything is ended, and the stack goes back to its normal settings.

Writes docs/qc/evidence/phase-8-capacity.json. Docker must have the machine to itself: the
dev stack's services stopped, nothing else heavy running, and the laptop on mains power.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2 as httpx

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:18000"
FILES = [
    "-f", "infra/compose/docker-compose.prod-local.yml",
    "-f", "infra/compose/docker-compose.prod-local.capacity.yml",
]  # fmt: skip
BASE = FILES[:2]
EVIDENCE = ROOT / "docs/qc/evidence/phase-8-capacity.json"
SLOW_START_S = 120
MEMORY_LIMIT = 0.90
SCENARIO = "ttl-zero"
_UNITS = {
    "B": 1,
    "KiB": 1024,
    "MiB": 1024**2,
    "GiB": 1024**3,
    "kB": 1000,
    "MB": 1000**2,
    "GB": 1000**3,
}


def sh(argv: list[str], *, check: bool = True) -> str:
    result = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603
    if check and result.returncode != 0:
        sys.exit(f"{' '.join(argv[:4])}... failed: {result.stderr[-1500:]}")
    return result.stdout


def compose(files: list[str], *args: str) -> None:
    env_file = ["--env-file", ".env"] if (ROOT / ".env").exists() else []
    sh(["docker", "compose", *files, *env_file, *args])


def _bytes(text: str) -> float:
    match = re.match(r"([\d.]+)\s*([A-Za-z]+)", text.strip())
    return float(match.group(1)) * _UNITS.get(match.group(2), 1) if match else 0.0


def memory() -> dict[str, float]:
    """Memory in use by every container, by sandboxes, and Docker's total (bytes)."""
    total = float(sh(["docker", "info", "--format", "{{.MemTotal}}"]).strip())
    rows = sh(["docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.MemUsage}}"])
    used = sandboxes = 0.0
    for line in rows.splitlines():
        name, usage = line.split("\t", 1)
        mem = _bytes(usage.split("/")[0])
        used += mem
        if name.startswith("dg-"):
            sandboxes += mem
    return {"total": total, "used": used, "sandboxes": sandboxes}


def on_battery() -> bool:
    out = sh(
        ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Battery).BatteryStatus"],
        check=False,
    )
    return out.strip() == "1"  # 1: discharging


class Session:
    def __init__(self, client: httpx.Client, n: int) -> None:
        # Its own address: guest-token issuance is limited per client.
        self.headers = {"x-forwarded-for": f"198.19.{n // 250}.{n % 250 + 1}"}
        token = client.post("/v1/guest-tokens", headers=self.headers).raise_for_status().json()
        self.token = token["token"]
        self.headers["x-guest-token"] = self.token
        started = client.post(
            "/v1/attempts", json={"scenario_slug": SCENARIO}, headers=self.headers
        )
        if started.status_code != 202:
            raise RuntimeError(f"start refused: {started.status_code} {started.text[:200]}")
        self.id = started.json()["id"]
        self.started = time.monotonic()

    def state(self, client: httpx.Client) -> str:
        return client.get(f"/v1/attempts/{self.id}", headers=self.headers).json()["state"]

    def touch(self, client: httpx.Client) -> None:
        client.post(f"/v1/attempts/{self.id}/touch", headers=self.headers)

    def end(self, client: httpx.Client) -> None:
        client.delete(f"/v1/attempts/{self.id}", headers=self.headers)


def ramp(
    client: httpx.Client, most: int, live: list[Session]
) -> tuple[list[Session], list[dict[str, Any]], str]:
    """Start sessions into `live` (the caller ends them, whatever happens here)."""
    steps: list[dict[str, Any]] = []
    while len(live) < most:
        try:
            s = Session(client, len(live))
        except (RuntimeError, httpx.HTTPError) as exc:
            return live, steps, f"start refused at {len(live) + 1}: {exc}"
        live.append(s)  # ended at the end, whatever happens
        try:
            state = s.state(client)
            while state == "provisioning" and time.monotonic() - s.started < SLOW_START_S + 60:
                time.sleep(1)
                state = s.state(client)
        except httpx.HTTPError as exc:
            # The API itself stopped answering: that is saturation too.
            return live, steps, f"the API stopped answering at {len(live)} sessions ({exc!r})"
        live.pop()
        seconds = round(time.monotonic() - s.started, 1)
        for other in live:
            other.touch(client)  # nobody idles out while the ramp goes on
        mem = memory()
        steps.append(
            {
                "sessions": len(live) + (state == "active"),
                "time_to_active_s": seconds if state == "active" else None,
                "state": state,
                "memory_used_gb": round(mem["used"] / 1024**3, 2),
                "sandbox_memory_gb": round(mem["sandboxes"] / 1024**3, 2),
                "docker_total_gb": round(mem["total"] / 1024**3, 2),
            }
        )
        print(json.dumps(steps[-1]), file=sys.stderr, flush=True)
        if state != "active":
            s.end(client)
            return live, steps, f"session {len(live) + 1} never became active ({state})"
        live.append(s)
        if seconds > SLOW_START_S:
            return live, steps, f"session {len(live)} took {seconds} s to start"
        if mem["used"] > MEMORY_LIMIT * mem["total"]:
            return live, steps, f"Docker memory over {MEMORY_LIMIT:.0%} at {len(live)} sessions"
    return live, steps, f"reached --max {most}"


def load(live: list[Session], vus: int, duration: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        sessions = [{"id": s.id, "token": s.token} for s in live]
        (Path(tmp) / "sessions.json").write_text(json.dumps(sessions), encoding="utf-8")
        (Path(tmp) / "api.js").write_text(
            (ROOT / "infra/capacity/api.js").read_text(encoding="utf-8"), encoding="utf-8"
        )
        out = subprocess.run(  # noqa: S603
            [  # noqa: S607
                "docker",
                "run",
                "--rm",
                "--network",
                "devgrill-prod_default",
                "-v",
                f"{tmp}:/capacity",
                "-e",
                f"VUS={vus}",
                "-e",
                f"DURATION={duration}",
                "grafana/k6:2.3.0",
                "run",
                "--quiet",
                "--summary-export",
                "/capacity/summary.json",
                "/capacity/api.js",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        summary_file = Path(tmp) / "summary.json"
        summary = json.loads(summary_file.read_text()) if summary_file.exists() else {}
    metrics = summary.get("metrics", {})

    def trend(name: str) -> dict[str, float]:
        values = metrics.get(name, {})
        return {k: round(v, 1) for k, v in values.items() if k in ("med", "p(95)", "p(99)", "max")}

    return {
        "vus": vus,
        "duration": duration,
        "requests": metrics.get("http_reqs", {}).get("count"),
        "failed_rate": metrics.get("http_req_failed", {}).get("value"),
        "read_ms": trend("http_req_duration{kind:read}"),
        "write_ms": trend("http_req_duration{kind:write}"),
        "by_endpoint_ms": {
            name: trend(f"http_req_duration{{name:{name}}}")
            for name in ("library", "workspace", "attempt", "files", "message", "touch")
        },
        "k6_exit": out.returncode,
        "k6_tail": out.stdout[-800:] + out.stderr[-800:],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--max", type=int, default=20)
    parser.add_argument("--vus", type=int, default=50)
    parser.add_argument("--duration", default="90s", help="how long they stay, after 30 s arriving")
    args = parser.parse_args()
    if on_battery():
        sys.exit("on battery: the laptop runs about 3x slower; plug in first")
    compose(FILES, "up", "-d", "--wait", "--force-recreate", "api", "worker", "gateway")
    idle = memory()
    result: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "scenario": SCENARIO}
    live: list[Session] = []
    try:
        with httpx.Client(base_url=API, timeout=30) as client:
            _, steps, stopped = ramp(client, args.max, live)
            ready = [st for st in steps if st["state"] == "active"]
            result |= {"steps": steps, "stopped_because": stopped, "sessions": len(ready)}
            if ready and "API stopped" not in stopped:
                result["api"] = load(live, args.vus, args.duration)
    finally:
        with httpx.Client(base_url=API, timeout=60) as client:
            for s in live:
                with contextlib.suppress(httpx.HTTPError):  # its time limit ends it anyway
                    s.end(client)
        compose(BASE, "up", "-d", "--wait", "--force-recreate", "api", "worker", "gateway")
    active = [s for s in result.get("steps", []) if s["time_to_active_s"] is not None]
    if active:
        times = sorted(s["time_to_active_s"] for s in active)
        per = (active[-1]["sandbox_memory_gb"]) / len(active)
        result["time_to_active_s"] = {"p50": times[len(times) // 2], "max": times[-1]}
        result["memory_per_session_gb"] = round(per, 2)
        result["platform_memory_gb"] = round(idle["used"] / 1024**3, 2)
        result["docker_total_gb"] = round(idle["total"] / 1024**3, 2)
        free_for_sandboxes = (8 * MEMORY_LIMIT) - idle["used"] / 1024**3
        result["sessions_per_8gb"] = int(free_for_sandboxes // per) if per else None
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k != "steps"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
