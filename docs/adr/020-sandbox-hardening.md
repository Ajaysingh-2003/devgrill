# 020. Sandbox hardening on Docker Desktop

- Status: accepted (2026-11-10)
- Deciders: owner
- Related: ADR 007 (sandbox driver), ADR 012 (isolation), ADR 013 (budget), PLAN §12.2 and Phase 8

## Context

Phase 3 gave every sandbox its own `internal: true` network, cgroup limits (CPU, memory without swap, pids), `no-new-privileges` and no `NET_RAW`. Phase 8 asks for more before anyone else plays on this machine:

- dropped capabilities;
- a read-only root filesystem where possible;
- never a Docker socket in a sandbox;
- fork bomb, disk fill and memory hog all contained.

Two facts about this machine shaped the answer:

- **Docker Desktop can't cap a container's disk.** `--storage-opt size=` needs overlay2 on XFS with project quotas. Docker Desktop's VM uses ext4, so a container's writable layer is unbounded.
- **Docker's archive API refuses a read-only container,** even for its writable in-memory paths (`container rootfs is marked read-only`). The driver used that API for every file it copied in or out: source repos, patches, deploys and the editor.

## Decision

### No capabilities unless a service names them

Every sandbox container starts with `CapDrop: ALL`. A service in `base-app.yaml` may add back only `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID` and `SETUID`, which the schema enforces. Postgres and Valkey are the only services that do: their entrypoints start as root, fix the data folder's owner and switch to their own user. Anything that reaches the kernel or the network stack (`SYS_ADMIN`, `NET_ADMIN`, `NET_RAW`, `SYS_PTRACE`, `MKNOD`...) can't be asked for at all.

Also set on every container:

- `Privileged: false`, empty `Binds` and `Mounts`;
- private IPC and cgroup namespaces;
- `oom_score_adj` 500, so under memory pressure the kernel kills sandbox processes before the platform's.

### Read-only where nothing is deployed into it

A service can be `read_only`, with `writable` paths as sized tmpfs (in memory, counted against its memory limit):

- **The player's root shell (`tools`)** has `/workspace` 192 MB, `/tmp` 96 MB and `/root` 16 MB writable.
- **The exporters, the cache and the payment provider** are read-only too.

A read-only service can't take `files` or be patchable:

- Docker can't copy into it before it starts.
- A deploy's code would vanish with the tmpfs when the service restarts.

The API, the worker, Postgres and Toxiproxy therefore keep a writable root.

### Files go in and out through `tar` in the container

`_put` streams a tar into `head -c <size> | tar -x` in the running container. `head` hands tar exactly the archive, so it ends without needing end-of-input. `_get` and `read_file` read with `tar -c` and `cat` in the same way, and the editor's size limit is checked inside the container, so a huge file never crosses the API. Docker's archive API stays only for files copied into a container before it starts.

### Disk: a cap per file, and a measured budget per service

Each service has a `disk_mb` budget: 256 MB by default and 2 GB for Postgres, whose write-ahead log alone can reach 1 GB under heavy writes. Two things enforce it:

- **Per file:** `RLIMIT_FSIZE` at the budget. One big file stops at once ("File size limit exceeded").
- **Total:** the monitor activity asks Docker for each container's `SizeRw` every 4 s. A service over its budget signals the workflow (`limit`), the attempt ends `failed`, and the workspace says what happened in the player's words ("The api service wrote 300 MB to disk, more than its 256 MB limit...").

The shell's tmpfs folders don't count: they fill up and report "No space left on device".

## Consequences

- **Positive:**
  - Every attempt in `scripts/red_team.py` is held. Evidence is in `docs/qc/evidence/phase-8-red-team.json`, written up in `docs/qc/phase-8-red-team.md`.
  - The player's shell has no capabilities at all, and its system files can't be changed.
  - Nothing a sandbox writes outlives it, and a disk fill stops the one attempt, not the machine.
- **Negative:**
  - **Overshoot:** the disk budget is measured, not enforced. Many files written fast can pass it by what the disk writes in about 4 s (about 600 MB/s here), before the attempt is stopped and the sandbox destroyed. The per-file cap and the tmpfs folders close the easy paths. A server (Track H) should use XFS project quotas, which make the budget exact.
  - **Players lose a little:** no `ping` (no raw sockets, as before) and no `sudo`-like tricks. Shell history lives in a 16 MB `/root` that goes with the sandbox.
  - **The gateway still answers:** the sandbox network's gateway (the Docker VM) refuses connections rather than dropping them. Nothing listens there, but on a server the host firewall should drop sandbox traffic to the host outright (Track H: nftables default-deny).
- **Not done:**
  - User namespaces (`userns-remap`): Docker Desktop doesn't support them. Sysbox on the Track H server gives the same effect.

## Alternatives considered

- **A disk-backed volume per sandbox with a size limit.** Docker's `local` volumes can be tmpfs with a size, but that is memory, and a loop-mounted file system per sandbox needs root on the host. Rejected for Docker Desktop.
- **Throttling disk writes (`BlkioDeviceWriteBps`).** It needs the VM's device path, which Docker Desktop doesn't expose in a stable way. Rejected. The per-file cap does more for less.
- **Dropping the watchdog and relying on Docker Desktop's disk image size.** That fills the whole VM, and every sandbox and the platform's own containers with it. Rejected.
