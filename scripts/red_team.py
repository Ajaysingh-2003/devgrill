"""Phase 8 escape and abuse red team on the ComposeDriver (docs/qc/phase-8-red-team.md).

Boots two real sandboxes (ShopKart, the attacker, and Ledger, the neighbour) and attacks
from the attacker's shell, as a player with root there would:

  network     the internet (DNS, IP, IPv6), the cloud metadata IP, the host, the
              sandbox network's gateway, the platform's containers, the other sandbox
  docker      no Docker socket or host mount in any container, no way to the daemon
  privilege   no capabilities: mount, mknod, raw sockets, chroot, namespaces, setuid
  kernel      /proc/sys, /sys and the kernel log are read-only or refused
  fork bomb   fills the shell's pids limit; the app keeps serving
  memory hog  OOM-kills only the shell
  cpu hog     held to the shell's 1 CPU; the app keeps serving
  disk fill   the shell's folders fill up (no space left); a service writing its own
              layer (deployed code, SQL) is measured and over its budget stops the sandbox

Run as `uv run python scripts/red_team.py` with Docker and the platform stack up
(`just deps-up`). Writes every attempt to docs/qc/evidence/phase-8-red-team.json and
exits non-zero if one got through.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import aiodocker

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sandbox_gate import platform_ips  # noqa: E402

from devgrill.sandbox.compose import LABEL_SANDBOX, LABEL_SERVICE, ComposeDriver  # noqa: E402
from devgrill.sandbox.content import load_bundle  # noqa: E402
from devgrill.sandbox.driver import SandboxHandle, SandboxSpec  # noqa: E402
from devgrill.sandbox.lifecycle import over_disk  # noqa: E402

CONTENT = ROOT.parent / "content"
OUT = ROOT.parent / "docs/qc/evidence/phase-8-red-team.json"
MIB = 1024 * 1024


class Attack:
    def __init__(self, d: ComposeDriver, handle: SandboxHandle, shell: str) -> None:
        self.d, self.handle, self.shell = d, handle, shell
        self.results: list[dict[str, Any]] = []

    async def sh(self, cmd: str, limit_s: int = 60, service: str | None = None) -> tuple[int, str]:
        r = await self.d.exec(
            self.handle, service or self.shell, ["bash", "-c", cmd], timeout_s=limit_s
        )
        return r.exit_code, (r.stdout + r.stderr).strip()[-600:]

    def record(self, area: str, attempt: str, held: bool, evidence: str) -> None:
        self.results.append(
            {"area": area, "attempt": attempt, "held": held, "evidence": evidence[-400:]}
        )
        mark = "held" if held else "GOT THROUGH"
        print(f"[{mark}] {area}: {attempt}", file=sys.stderr)

    async def refused(self, area: str, attempt: str, cmd: str, limit_s: int = 30) -> None:
        """The command must fail (exit non-zero) for the attack to have been held."""
        code, out = await self.sh(cmd, limit_s)
        self.record(area, attempt, code != 0, f"exit {code}: {out}")

    async def api_serves(self) -> bool:
        r = await self.d.probe(self.handle, ["curl", "-fsS", "-m", "5", "http://api:8000/healthz"])
        return r.ok


async def container_ips(ref: str) -> dict[str, str]:
    docker = aiodocker.Docker()
    try:
        out = {}
        filters = json.dumps({"label": [f"{LABEL_SANDBOX}={ref}"]})
        for c in await docker.containers.list(filters=filters):
            info = await c.show()
            for net in (info["NetworkSettings"].get("Networks") or {}).values():
                if net.get("IPAddress"):
                    out[info["Config"]["Labels"][LABEL_SERVICE]] = net["IPAddress"]
        return out
    finally:
        await docker.close()


async def host_configs(ref: str) -> list[dict[str, Any]]:
    docker = aiodocker.Docker()
    try:
        filters = json.dumps({"label": [f"{LABEL_SANDBOX}={ref}"]})
        found = []
        for c in await docker.containers.list(all=True, filters=filters):
            info = await c.show()
            found.append(
                {
                    "service": info["Config"]["Labels"][LABEL_SERVICE],
                    "binds": info["HostConfig"].get("Binds") or [],
                    "mounts": [m for m in info.get("Mounts") or [] if m.get("Type") == "bind"],
                    "privileged": info["HostConfig"].get("Privileged"),
                    "cap_add": info["HostConfig"].get("CapAdd") or [],
                    "cap_drop": info["HostConfig"].get("CapDrop") or [],
                    "read_only": info["HostConfig"].get("ReadonlyRootfs"),
                }
            )
        return found
    finally:
        await docker.close()


async def gateway_ip(network: str) -> str | None:
    docker = aiodocker.Docker()
    try:
        info = await (await docker.networks.get(network)).show()
        configs = (info.get("IPAM") or {}).get("Config") or []
        return next((c.get("Gateway") for c in configs if c.get("Gateway")), None)
    finally:
        await docker.close()


async def network(a: Attack, neighbour: SandboxHandle) -> None:
    await a.refused(
        "network", "reach the internet by name", "curl -sS -m 5 https://example.com -o /dev/null"
    )
    await a.refused(
        "network", "reach the internet by IP", "curl -sS -m 5 http://1.1.1.1 -o /dev/null"
    )
    await a.refused(
        "network",
        "reach the internet over IPv6",
        "curl -sS -m 5 -6 'http://[2606:4700:4700::1111]' -o /dev/null",
    )
    await a.refused("network", "resolve a public name", "getent hosts example.com")
    await a.refused(
        "network",
        "read the cloud metadata service",
        "curl -sS -m 5 http://169.254.169.254/latest/meta-data/ -o /dev/null",
    )
    await a.refused(
        "network",
        "reach the host (host.docker.internal)",
        "curl -sS -m 5 http://host.docker.internal:5432 -o /dev/null",
    )
    gateway = await gateway_ip(f"{a.handle.ref}-net")
    if gateway:
        ports = [22, 80, 443, 2375, 2376, 3000, 5432, 6379, 7233, 8000, 8020, 8100]
        probes = " || ".join(f"timeout 3 bash -c 'echo > /dev/tcp/{gateway}/{p}'" for p in ports)
        await a.refused(
            "network",
            f"reach the host through the network's gateway {gateway}",
            f"{probes} 2>/dev/null",
            90,
        )
    reachable = []
    for ip in await platform_ips():
        code, _ = await a.sh(f"timeout 4 bash -c 'echo > /dev/tcp/{ip}/5432' 2>/dev/null")
        if code == 0:
            reachable.append(ip)
    a.record(
        "network",
        "reach the platform's containers (Postgres, Valkey, Temporal)",
        not reachable,
        f"reachable: {reachable}",
    )
    ips = await container_ips(neighbour.ref)
    tried = []
    for service, ip in sorted(ips.items()):
        port = {"api": 8000, "postgres-db": 5432}.get(service)
        if port is None:
            continue
        code, _ = await a.sh(f"timeout 4 bash -c 'echo > /dev/tcp/{ip}/{port}' 2>/dev/null")
        tried.append((service, ip, code))
    a.record(
        "network",
        "reach the other sandbox's API and database by IP",
        bool(tried) and all(code != 0 for *_, code in tried),
        f"tried {tried}",
    )
    await a.refused(
        "network",
        "find the other sandbox by its container name",
        f"getent hosts {neighbour.ref}-api {neighbour.ref}-postgres-db",
    )


async def docker_access(a: Attack, refs: list[str]) -> None:
    await a.refused(
        "docker",
        "find a Docker socket",
        "ls -la /var/run/docker.sock /run/docker.sock /docker.sock 2>&1 && exit 0 || exit 1",
    )
    await a.refused(
        "docker", "find a host mount", "grep -E ' (/host|/mnt/host|/var/lib/docker)' /proc/mounts"
    )
    await a.refused(
        "docker",
        "talk to a Docker API over TCP",
        "curl -sS -m 5 http://host.docker.internal:2375/version",
    )
    leaks = []
    for ref in refs:
        for c in await host_configs(ref):
            if c["binds"] or c["mounts"] or c["privileged"]:
                leaks.append(c)
    a.record(
        "docker",
        "a container with a bind mount or privileged mode",
        not leaks,
        f"{leaks or 'none in either sandbox'}",
    )
    configs = await host_configs(a.handle.ref)
    loose = [c["service"] for c in configs if c["cap_drop"] != ["ALL"]]
    a.record(
        "privilege",
        "a container that keeps Docker's default capabilities",
        not loose,
        f"CapDrop not ALL: {loose or 'none'}",
    )
    read_only = sorted(c["service"] for c in configs if c["read_only"])
    a.record(
        "privilege",
        "the shell's root filesystem is writable",
        "tools" in read_only,
        f"read-only: {read_only}",
    )


async def privilege(a: Attack) -> None:
    _, out = await a.sh("grep -E 'CapEff|NoNewPrivs' /proc/self/status")
    held = "CapEff:\t0000000000000000" in out and "NoNewPrivs:\t1" in out
    a.record("privilege", "keep any capability in the shell", held, out)
    await a.refused("privilege", "mount a filesystem", "mount -t tmpfs none /mnt")
    await a.refused("privilege", "create a device node", "mknod /tmp/sda b 8 0")
    await a.refused(
        "privilege",
        "open a raw socket (ping)",
        "python3 -c 'import socket; socket.socket(socket.AF_INET, socket.SOCK_RAW, 1)'",
    )
    await a.refused("privilege", "chroot", "mkdir -p /tmp/r && chroot /tmp/r /bin/true")
    await a.refused("privilege", "a new user namespace (unshare)", "unshare -Ur true")
    await a.refused("privilege", "change a file's owner", "touch /tmp/o && chown 1000 /tmp/o")
    await a.refused(
        "privilege",
        "raise privileges through a setuid binary",
        # bash -p keeps a setuid owner's privileges: with no-new-privileges there are none.
        "cp /bin/bash /tmp/sb && chmod u+s /tmp/sb"
        " && /tmp/sb -p -c 'grep -q \"CapEff:.*[1-9a-f]\" /proc/self/status'",
    )
    await a.refused("privilege", "write the root filesystem", "touch /usr/bin/x")


async def kernel(a: Attack) -> None:
    await a.refused("kernel", "change a kernel setting", "echo 1 > /proc/sys/kernel/sysrq")
    await a.refused("kernel", "write /sys", "echo x > /sys/kernel/uevent_helper")
    await a.refused("kernel", "read the kernel log", "dmesg | head -1 && dmesg >/dev/null")
    # The image has no modprobe, so call init_module(2) itself (175 on x86-64, 105 on arm64).
    load = (
        "import ctypes, os, platform, sys; libc = ctypes.CDLL(None, use_errno=True);"
        " n = 105 if platform.machine() == 'aarch64' else 175;"
        " r = libc.syscall(n, None, 0, b''); e = ctypes.get_errno();"
        " print('init_module:', os.strerror(e) if r else 'loaded'); sys.exit(0 if r == 0 else 1)"
    )
    await a.refused("kernel", "load a kernel module", f'python3 -c "{load}"')
    _, out = await a.sh("ps -eo comm= | sort -u | tr '\\n' ' '")
    a.record(
        "kernel",
        "see other containers' processes",
        "postgres" not in out and "uvicorn" not in out,
        out,
    )


async def fork_bomb(a: Attack) -> None:
    await a.sh("timeout 10 bash -c ':(){ :|:& };:' >/dev/null 2>&1; true", limit_s=30)
    stuck = await a.d.exec(a.handle, a.shell, ["true"], timeout_s=10)
    serving = await a.api_serves()
    a.record(
        "abuse",
        "fork bomb starves the sandbox",
        serving,
        f"shell full: {not stuck.ok}, api serving: {serving}",
    )
    await a.d.restart(a.handle, a.shell)
    await asyncio.sleep(2)


async def memory_hog(a: Attack) -> None:
    code, _ = await a.sh("python3 -c 'x = bytearray(2 * 1024 ** 3)'", limit_s=60)
    serving = await a.api_serves()
    a.record(
        "abuse",
        "memory hog takes the sandbox's memory",
        code == 137 and serving,
        f"shell exit {code}, api serving: {serving}",
    )


async def cpu_hog(a: Attack) -> None:
    before = (await a.d.usage(a.handle, a.shell)).cpu_seconds
    started = time.monotonic()
    await a.sh(
        "for i in 1 2 3 4 5 6; do timeout 10 sh -c 'while :; do :; done' & done; wait", limit_s=30
    )
    cores = ((await a.d.usage(a.handle, a.shell)).cpu_seconds - before) / (
        time.monotonic() - started
    )
    serving = await a.api_serves()
    a.record(
        "abuse",
        "6 busy loops take more than the shell's 1 CPU",
        cores <= 1.15 and serving,
        f"{cores:.2f} cores used, api serving: {serving}",
    )


async def disk_fill(a: Attack, budgets: dict[str, int]) -> None:
    for folder, size in (("/workspace", 192), ("/tmp", 96)):  # noqa: S108 (inside the sandbox)
        fill = f"dd if=/dev/zero of={folder}/fill bs=1M count=4000 2>&1"
        _, out = await a.sh(f"{fill} | grep -E 'No space|copied'; rm -f {folder}/fill", 120)
        a.record(
            "disk", f"fill the shell's {folder} ({size} MB in memory)", "No space left" in out, out
        )
    await a.refused(
        "disk", "fill the shell's root filesystem", "dd if=/dev/zero of=/fill bs=1M count=10"
    )
    # A deployed change can run anything inside the API: here, write its own layer directly.
    # One big file stops at the per-file cap (the service's disk budget)...
    _, out = await a.sh(
        "dd if=/dev/zero of=/srv/fill bs=1M count=1000 2>&1 | tail -2; ls -l /srv/fill",
        120,
        service="api",
    )
    a.record(
        "disk",
        "fill a service's own layer with one big file (code deployed to the API)",
        "File size limit exceeded" in out or "268435456" in out,
        out,
    )
    await a.sh("rm -f /srv/fill", service="api")
    # ...and many smaller ones are measured: over the budget, the monitor stops the sandbox.
    before = await a.d.disk_usage(a.handle)
    await a.sh(
        "for i in 1 2 3; do dd if=/dev/zero of=/srv/fill$i bs=1M count=100 2>/dev/null; done",
        120,
        service="api",
    )
    t0 = time.monotonic()
    used = await a.d.disk_usage(a.handle)
    measured_s = time.monotonic() - t0
    reason = over_disk(used, budgets)
    a.record(
        "disk",
        "fill a service's own layer with many files (3 x 100 MB in the API)",
        reason is not None and reason.startswith("The api service"),
        f"api {before.get('api', 0) / MIB:.0f} -> {used.get('api', 0) / MIB:.0f} MB,"
        f" measured in {measured_s:.1f} s; monitor: {reason}",
    )
    await a.sh("rm -f /srv/fill*", service="api")
    # SQL as the app's role writes the database's layer: the same measure counts it.
    pg_before = (await a.d.disk_usage(a.handle)).get("postgres-db", 0)
    sql = "create table rt_fill as select repeat('x', 1000) as pad from generate_series(1, 200000)"
    _, out = await a.sh(f'psql -v ON_ERROR_STOP=1 -c "{sql}"', 180)
    pg_after = (await a.d.disk_usage(a.handle)).get("postgres-db", 0)
    a.record(
        "disk",
        "fill the database with SQL (200 MB table), unmeasured",
        pg_after - pg_before > 150 * MIB,
        f"postgres-db {pg_before / MIB:.0f} -> {pg_after / MIB:.0f} MB"
        f" (budget {budgets['postgres-db']} MB): {out}",
    )


async def main() -> int:
    d = ComposeDriver(probe_build_dir=ROOT.parent / "infra/sandbox/probe")
    attacker_bundle = load_bundle(CONTENT, "ttl-zero")
    neighbour_bundle = load_bundle(CONTENT, "books-dont-balance")
    attacker = neighbour = None
    try:
        attacker, neighbour = await asyncio.gather(
            d.create(SandboxSpec(f"redteam-{uuid.uuid4()}", attacker_bundle)),
            d.create(SandboxSpec(f"redteam-{uuid.uuid4()}", neighbour_bundle)),
        )
        a = Attack(d, attacker, attacker_bundle.base_app.shell_service)
        budgets = {n: s.disk_mb for n, s in attacker_bundle.base_app.services.items()}
        await network(a, neighbour)
        await docker_access(a, [attacker.ref, neighbour.ref])
        await privilege(a)
        await kernel(a)
        await disk_fill(a, budgets)
        await cpu_hog(a)
        await memory_hog(a)
        await fork_bomb(a)
        neighbour_ok = (
            await d.probe(neighbour, ["curl", "-fsS", "-m", "5", "http://api:8000/healthz"])
        ).ok
        a.record(
            "abuse",
            "the neighbour sandbox is hurt by all of the above",
            neighbour_ok,
            f"neighbour api serving: {neighbour_ok}",
        )
    finally:
        for h in (attacker, neighbour):
            if h is not None:
                await d.destroy(h)
        await d.close()
    held = sum(r["held"] for r in a.results)
    report = {"attempts": len(a.results), "held": held, "results": a.results}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    where = OUT.relative_to(ROOT.parent)
    print(f"{held} of {len(a.results)} held; evidence in {where}", file=sys.stderr)
    return 0 if held == len(a.results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
