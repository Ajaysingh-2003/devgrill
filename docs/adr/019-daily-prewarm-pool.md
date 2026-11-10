# 019. A pre-warmed pool for the Daily drill

- Status: accepted (2026-11-10)
- Deciders: owner
- Related: ADR 007 (sandbox driver), ADR 013 (access tiers), ADR 017 (daily rotation), PLAN §12.4 and Phase 7

## Context

Everyone plays the same Daily drill, and starting one boots a whole base app first: containers, health checks, then the git history, faults and load. PLAN asks for "N booted sandboxes of the Daily Incident ready". Two things made that more than a counter:

- **A sandbox was named after its attempt** (`dg-<attempt id>`), and every part of the platform worked the name out again from the attempt id. A sandbox booted before any attempt exists can't have that name, and Docker can't relabel a running container.
- **The deploy history is dated relative to now** ("5 min ago"). Written at boot, a sandbox that waits an hour shows an hour-old deploy, and the drill's story no longer reads.

## Decision

### What a warm sandbox is

It's the Daily drill's base app booted under its own name (`dg-w` and 10 hex characters), with its services up and healthy, and nothing else: no attempt, no faults, no load and no git history. `ComposeDriver.create(..., ref=, repos=False)` boots it, and `init_repos` writes the history when it's claimed.

### Claiming it

`sandbox.provision` tries a claim before booting. The claim is one Lua call on Valkey (pop the ref from `prewarm:ready:<slug>`, then mark it claimed), so a sandbox goes to one attempt only. The claimed sandbox is used only if:

- it was booted from the same content (a hash of the slug and the base app's spec); and
- every service is running and healthy.

Otherwise it is destroyed and the attempt boots cold, as before. A claimed start then writes the history, applies the faults due before T and starts the load, and the player sees the boot steps they always see, minus "services".

### Finding a sandbox: by its session, not by the attempt id

The sandbox's name lives where it already did, in `sandbox_sessions.external_ref`. The worker's activities and the gateway now read it from there, falling back to the old derived name. A reset destroys a claimed sandbox and boots a fresh one under the attempt's own name, and the session follows it.

### Keeping the pool

A Temporal schedule runs `PrewarmPool` every two minutes, never two at once, and reconciles Valkey's lists against Docker, which is the truth about what exists. It:

1. **Takes back** any ready sandbox that no longer fits (yesterday's drill, or a changed base app), then destroys it. Taking it back first means a claim can't race the destroy.
2. **Destroys warm sandboxes nobody owns:** ones it lost track of, and claims that never reached a session within 15 minutes (a worker that died mid-provision).
3. **Boots new ones** up to `SANDBOX_PREWARM_DAILY` (default 1), while the machine has fewer than `sandbox_max_live + N` sandboxes.

A claimed sandbox belongs to its attempt, and the attempt's teardown destroys it as it destroys any sandbox.

## Consequences

- **Positive:**
  - The Daily starts without the boot. Measured on this laptop: see `docs/qc/phase-7.md`.
  - Retried provisions and resets keep working, because the sandbox's name comes from one place.
  - Turning it off is a setting (`SANDBOX_PREWARM_DAILY=0`), and CI runs with it off so its runs are repeatable.
- **Negative:**
  - A warm sandbox holds its base app's memory all day, whether anyone plays or not. It sits outside `sandbox_max_live`, so the fleet cap no longer bounds the total.
  - Valkey is now part of starting a sandbox. If Valkey is down, the claim fails and the start boots cold, so a slow start, not a failed one.
  - The pool only helps the Daily. Other drills boot as before.
- **Not done:**
  - Measuring how many warm sandboxes are worth keeping. That belongs with the capacity test in Phase 8.

## Alternatives considered

- **Rename the containers on claim.** Rejected: Docker can rename containers, but not change their labels or the network's name, and the labels are how the driver finds a sandbox.
- **Pre-warm images and caches only.** That's already done (`ensure_images`): the boot itself is what's left.
- **A warm sandbox per drill.** Rejected: 20 base apps idle all day for drills mostly played once. The Daily is the one everyone plays at once.
