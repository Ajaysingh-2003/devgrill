# Sandbox start failures

**Dashboard:** "DevGrill: platform SLOs" (Grafana, http://localhost:3300):

- *Attempt start success* under 99%;
- *Time to active* p95 over 90 s;
- rows in *Sandbox start failures*.

**What players see:** "Your practice system stopped working" before the drill ever starts, or a boot sequence that never finishes.

The SLI counts attempts that got a running sandbox, out of those that got one or failed trying. Attempts abandoned while still booting don't count either way.

## First five minutes

1. **Read the reasons.** The *Sandbox start failures* table shows each failed attempt's reason, which comes from the worker.
   - One drill only: its content is the suspect.
   - Every drill: the machine or Docker is.
2. **Is Docker up and healthy?**
   ```powershell
   docker info --format '{{.ServerVersion}} {{.MemTotal}}'
   docker ps --filter label=devgrill.managed=1 --format '{{.Names}} {{.Status}}' | Measure-Object -Line
   ```
3. **Worker logs** for `sandbox.created`, `SandboxError`, or "did not become healthy":
   ```powershell
   docker compose -f infra/compose/docker-compose.prod-local.yml logs --since 15m worker | Select-String sandbox
   ```

## Causes and fixes

| Reason in the table | Cause | Fix |
|---|---|---|
| `... did not become healthy` | A service in the base app can't start. Usually memory (OOM-killed in a loop) or a broken image | `docker logs dg-<ref>-<service>`. If it's memory, lower `SANDBOX_MAX_LIVE` or free memory. If it's an image, rebuild: `uv run python -m devgrill_content.cli test <slug>` |
| `capacity` (503 to players) | Fleet cap reached: working as designed | Nothing, or raise `SANDBOX_MAX_LIVE` only if the capacity test (docs/qc/phase-8-capacity.md) says the machine can take it |
| Docker API errors, `npipe`, `connection refused` | Docker Desktop is down or restarting | Start Docker Desktop. Running attempts fail and their workflows tear them down; players start again |
| Leftover containers or networks from crashed workers | A worker was killed mid-provision | `uv run python -m devgrill_content.cli sandboxes --sweep` removes sandboxes no attempt owns |
| `... over its ... MB limit` | Not a start failure: a player's code filled a disk budget (ADR 020) | Nothing. The attempt ended as designed, with that reason shown to the player |

## If it's widespread

Stop free and guest starts while you fix it: set `SANDBOX_FREE_STARTS=false` in `.env`, then restart the API. Pro starts continue up to capacity.

## Afterwards

If a drill's content was at fault, add it to the content backlog and run that drill's content job (`content.yml`, `scenario` input).
