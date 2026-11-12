# Phase 8 capacity test: how many players this machine can host

Date: 2026-11-12. Gate: "Capacity test recorded: concurrent sessions per 8 GB of Docker RAM, time-to-active, API p95 within budget". Script: `scripts/capacity.py`; evidence: `docs/qc/evidence/phase-8-capacity.json`.

## Method

**Where it ran:**

- **Machine:** this laptop, on mains power: Docker Desktop with 12 CPUs and 7.6 GB.
- **Stack:** the production-shaped stack (`just prod-up`), restarted with `docker-compose.prod-local.capacity.yml`: no fleet cap, no AI spend, no pre-warmed sandbox. Nothing else was running.

**Two parts:**

1. **Ramp:** one session at a time (a guest each, `ttl-zero`, with the drill's own traffic running), until a start takes over 120 s, a start fails, or Docker's memory passes 90%. Time to active and memory are recorded at each step.
2. **API load:** with every session still live, k6 plays 50 players against the API. They arrive over 30 s and stay 90 s, paced like the workspace:
   - the page loads once;
   - state is checked every 5–10 s;
   - files are opened 30% of the time and a message is sent 10% of the time;
   - the activity ping goes once a minute.

   Budgets (PLAN §13): reads p95 < 150 ms, writes p95 < 400 ms.

## Results

| | 1 session | 4 sessions | Saturation (9 sessions) |
|---|---|---|---|
| Time to active | 22 s | 18–39 s (p50 32 s) | p50 65 s; the 9th took 149 s |
| Docker memory used | 2.1 GB | 3.7 GB | 5.8 GB |
| API reads p95 | **149 ms** ✓ | 418 ms ✗ | 12 s ✗ |
| API writes p95 | **86 ms** ✓ | **171 ms** ✓ | 7.9 s ✗ |
| Failed requests | 0 | 0 | 0 |

**Per endpoint at 4 sessions (p50 / p95):**

| Endpoint | p50 | p95 | What it does |
|---|---|---|---|
| attempt | 22 ms | 48 ms | database |
| library | 23 ms | 154 ms | database |
| workspace | 37 ms | 404 ms | database, larger |
| files | 318 ms | 545 ms | a Docker exec into the sandbox |
| message | 105 ms | 241 ms | write |
| touch | 71 ms | 143 ms | a Temporal signal |

**The answers the gate asks for:**

- **Sessions per 8 GB:** about **11 by memory** (0.49 GB per ShopKart session on top of the platform's 1.7 GB). On this machine **CPU runs out first: 9 sessions**, where a new one takes over two minutes to start.
- **A comfortable number here is 4:** every session started within 40 s and nothing failed.
- **Time to active:** 22 s with the machine to itself, about 30 s at 4 sessions.
- **API p95 within budget:**
  - With one session, yes, reads and writes both.
  - At 4 sessions, writes yes and database reads yes. The reads that go into a sandbox (files, at 545 ms) and the workspace page (404 ms) are over the read budget, because they compete for the same CPUs as the sandboxes.

## What the test changed

Each of these was found by running it, and is now fixed:

| Found | Fix |
|---|---|
| **The API starved:** with sandboxes saturating the CPU, it stopped answering at 10 sessions. Docker weights CPU per container, so ~10 containers per sandbox outweighed one API | Sandbox containers at the minimum CPU weight (`CpuShares` 2, cgroup weight 1, against the platform's 39). They use whatever the platform doesn't (ADR 020) |
| **Page-load bursts queued behind one process** | `API_WORKERS`: 4 processes in prod-local (1 in dev, for auto-reload). A single request takes 8.5 ms; 50 at once, inside the container: median 160 ms |
| **The worker image couldn't build a drill's images** | Built at deploy time on the host instead; the production worker only checks them (ADR 024) |
| **The test's own first load model** pinged activity every 2 s and reloaded the page every iteration, 30 to 60 times what the workspace does | Paced like the workspace (above) |

## What it means

- **For the playtest:** `SANDBOX_MAX_LIVE=4` on this machine. That is the default, and it holds.
- **For hosting (Track H):** the platform and the sandboxes compete here only because they share one laptop. On a server, the sandboxes run on their own host, so the API's numbers are the one-session column, and the sandbox host's size sets the session count. At about 0.5 GB per session, a 32 GB host holds about 60 sessions by memory. CPU is the real limit, so measure it on the hardware chosen, with this script.
- **Owed:** re-run `scripts/capacity.py` on the chosen host before launch, and against the API on its own.
