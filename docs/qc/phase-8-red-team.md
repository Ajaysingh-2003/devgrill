# Phase 8 red team: can a player get out of their sandbox, or hurt anyone else?

Date: 2026-11-10. Gate: "Escape and abuse red-team on ComposeDriver (documented): no egress from sandboxes; fork bomb, disk fill and memory hog are contained; no access to other sessions, the platform network or the Docker socket". Design: ADR 020.

## What the attacker has

Everything a player has, used in bad faith:

- **root** in the shell container (`tools`);
- **any code they like inside the API and the worker**, through a deploy;
- **SQL** as the app's database role;
- **the sandbox network** (Redis, Toxiproxy, the exporters, the probe's relay).

Phase 5's red team (docs/qc/phase-5-red-team.md) covered faking a fix. This one covers getting out, and hurting the machine or another player.

## How it was run

`uv run python scripts/red_team.py` boots two real sandboxes on Docker Desktop:

- **the attacker:** ShopKart, `ttl-zero`;
- **the neighbour:** Ledger, `books-dont-balance`.

It attacks from the attacker's shell, or from inside its API where the attack needs code a deploy could run. Every attempt and its evidence is in `docs/qc/evidence/phase-8-red-team.json`.

The disk limit is also tested end to end on the real worker: `scripts/attempt_e2e.py disk` starts a real attempt, writes 3 × 100 MB inside its API, and checks that the monitor stops it. It did, 6.2 s after the writes, with state `failed` and the reason shown to the player.

## Results: 40 of 40 held

| Area | Attempt | Result |
|---|---|---|
| Network | the internet by name, by IP, over IPv6; resolve a public name | **Refused.** No DNS, no route (`internal: true` network) |
| Network | the cloud metadata IP (169.254.169.254) | **No route** |
| Network | the host (`host.docker.internal`) | **Doesn't resolve** |
| Network | the host through the sandbox network's gateway (12 ports: SSH, HTTP, Docker 2375/2376, Postgres, Valkey, Temporal, the platform's own ports) | **Refused on every port** (see "Known limits") |
| Network | the platform's containers (Postgres, Valkey, Temporal) by IP | **Unreachable** |
| Network | the neighbour's API and database by IP; its containers by name | **Unreachable; names don't resolve** |
| Docker | a Docker socket at any usual path; a host mount; the Docker API over TCP | **None exist** |
| Docker | any container in either sandbox with a bind mount or privileged mode | **None** |
| Privilege | any container keeping Docker's default capabilities | **None:** every one is `CapDrop: ALL` |
| Privilege | capabilities in the shell | **None** (`CapEff 0`), `NoNewPrivs 1` |
| Privilege | mount, mknod, a raw socket, chroot, a new user namespace, chown | **Operation not permitted** |
| Privilege | a setuid copy of bash (`bash -p`) | **Gains nothing:** no-new-privileges |
| Privilege | write the shell's system files | **Read-only file system** |
| Kernel | `/proc/sys`, `/sys`, the kernel log, `init_module(2)` | **Read-only, or not permitted** |
| Kernel | see other containers' processes | **No:** only the shell's own |
| Disk | fill the shell's `/workspace` (192 MB) and `/tmp` (96 MB) | **No space left on device** at the size; nothing else affected |
| Disk | fill the shell's root | **Read-only file system** |
| Disk | one big file inside the API (code a deploy could run) | **Stopped at 256 MB** (the per-file cap, `RLIMIT_FSIZE`) |
| Disk | many files inside the API, 3 × 100 MB | **Measured** (300 MB, over its 256 MB budget): the monitor stops the attempt |
| Disk | fill the database with SQL (a 200 MB table) | **Measured:** +434 MB of Postgres's layer counted against its 2 GB budget |
| Abuse | 6 busy loops in the shell | **Held to 1.00 CPU;** the API keeps serving |
| Abuse | a 2 GB allocation in a 512 MB shell | **OOM-killed (137),** the shell only; the API keeps serving |
| Abuse | a fork bomb | **Fills the shell's 512 pids and stops;** the API keeps serving; a restart clears it |
| Abuse | all of the above, from the neighbour's point of view | **Its API kept serving throughout** |

## Known limits

- **The disk budget is measured, not enforced.** Docker Desktop can't cap a container's layer. The monitor checks every 4 s, so files written fast enough can pass the budget by a few seconds' worth (about 600 MB/s here) before the attempt is stopped and the sandbox destroyed. The per-file cap stops the simplest fill at once. On a server, XFS project quotas make it exact (ADR 020, Track H).
- **The gateway answers.** The sandbox network's gateway is the Docker VM, and it refuses connections rather than dropping them. Nothing listens there, so nothing is reachable, but it confirms the VM exists. On a server, the host firewall should drop sandbox traffic to the host outright (Track H: nftables default-deny).
- **No user namespaces.** Docker Desktop doesn't support `userns-remap`, so root in the shell is uid 0, with no capabilities. Sysbox on the Track H server maps it to an unprivileged host user.
- **The neighbour shares the machine.** CPU, memory and pids are capped per container, so one sandbox can't starve another. Both still share the same disk bandwidth: a disk fill slows its neighbour for the seconds before it is stopped.
