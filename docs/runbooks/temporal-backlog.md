# Temporal backlog: work isn't being picked up

**Dashboard:** "DevGrill: platform health":

- *Starts stuck in provisioning* (more than 3 minutes) above 0;
- *Verify runs stuck* (more than 15 minutes) above 0.

**What players see:** a boot sequence that never ends, or "Checking your fix" spinning forever.

Every sandbox start, verify run, teardown and the daily jobs (rollover, pre-warm, maintenance) are Temporal workflows on the `devgrill-default` task queue. If no worker polls it, work piles up there.

## First five minutes

1. **Is a worker polling?**
   ```powershell
   docker compose -f infra/compose/docker-compose.prod-local.yml exec temporal temporal task-queue describe --task-queue devgrill-default --address 127.0.0.1:7233
   ```
   No pollers means the worker is down. A growing backlog with pollers means it's too slow.
2. **Worker logs:**
   ```powershell
   docker compose -f infra/compose/docker-compose.prod-local.yml logs --since 15m worker
   ```
   Look for `worker_started`, then errors or a crash loop.
3. **The Temporal UI:** http://localhost:18233. Open a stuck attempt's workflow (`attempt-<attempt id>`) and see which activity it waits on and how many retries it has had.

## Causes and fixes

| What you find | Fix |
|---|---|
| The worker isn't running | `docker compose ... up -d worker`. Workflows resume where they stopped: activities are idempotent, and a provision retried after a crash cleans up first |
| The worker runs, but one activity times out over and over (Docker slow, the machine on battery) | Fix the machine (power, memory). Long-stuck attempts can be ended: abandoning one from the UI tears its sandbox down |
| Temporal itself is unhealthy | `docker compose ... restart temporal`. Its state is in the `temporal` volume, so workflows survive a restart |
| A deploy changed workflow code, and old runs fail with non-determinism | Let the old runs fail (each tears its sandbox down) and new ones start clean. Next time, keep old code paths for running workflows |

## Afterwards

Check that no sandbox outlived its attempt: `uv run python -m devgrill_content.cli sandboxes`, then `--sweep` if any did.
