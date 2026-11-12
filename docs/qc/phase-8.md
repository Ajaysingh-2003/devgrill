# Phase 8 QC report: hardening and the local release candidate (M2)

Branch `phase-8`, PR 18. Plan: PLAN Phase 8. Decisions: ADRs 020 to 024.

## What was built

| PLAN task | What | Where |
|---|---|---|
| 1. Local sandbox hardening | Every container drops all capabilities (Postgres and Valkey keep the five their entrypoints need). The shell is read-only with sized in-memory folders. No binds, private IPC, `oom_score_adj` 500, a per-file size cap, and a measured disk budget that stops the attempt with a reason. Files go in and out through tar in the container | ADR 020, `devgrill/sandbox/compose.py`, `base-app.yaml` |
| 2. Production-shaped stack | Built images (`infra/docker`) behind Caddy at https://devgrill.localhost; `just prod-up`, `just prod-e2e` | ADR 024, `infra/compose/docker-compose.prod-local.yml`, docs/runbooks/prod-local.md |
| 3. Observability | Grafana's OTel image with traces from the API. SLO and health dashboards read from Postgres, each panel linked to its runbook. Five runbooks | ADR 024, `scripts/grafana_dashboards.py`, docs/runbooks |
| 4. Security review | ASVS 5.0 L2 checklist and gateway abuse checklist: 8 findings, 7 fixed, 1 accepted. Strict nonce CSP. Trivy image scans in CI (gitleaks, pip-audit and pnpm audit were already there). Backup script and restore drill | docs/qc/phase-8-security.md, ADR 023, docs/runbooks/backup-restore.md |
| 5. Privacy groundwork | "Download my data", "Delete my account" (recent sign-in required), daily retention, draft privacy notice and terms | ADR 022, `/privacy`, `/terms` |
| 6. Partition `attempt_events` | Monthly partitions, kept by the daily maintenance workflow | ADR 021, migration 0009 |
| 7. Local capacity test | k6 and a ramp driver on the production stack | `scripts/capacity.py`, below |
| 8. Playtest program | Three questions after every drill (`/admin/feedback`), a changelog (`/changelog`), the session guide | docs/playtest/ |

## Gate

| Item | Status | Evidence |
|---|---|---|
| Escape and abuse red team on the ComposeDriver | **Met** | 40 of 40 held: no egress; fork bomb, disk fill and memory hog contained; no access to other sessions, the platform or the Docker socket. docs/qc/phase-8-red-team.md |
| Postgres restored into a fresh container in under 30 minutes | **Met** | 8 s here; at scale, 1M event rows restore in 11 s. docs/runbooks/backup-restore.md, `docs/qc/evidence/phase-8-restore-drill.json` |
| `prod-local` passes the full e2e suite | **Met** | `just prod-e2e`: 88 passed, 2 skipped (the same two the local run skips), 2026-11-11. What it took is below |
| Capacity recorded: sessions per 8 GB, time to active, API p95 | **Met, with a caveat** | About 11 sessions per 8 GB by memory; CPU binds first here, at 9. 4 is comfortable (all active within 40 s). Time to active 22 s alone, about 30 s at 4. API p95 within budget with one session (reads 149 ms, writes 86 ms). At 4 sessions, writes and database reads stay within it, but reads that go into a sandbox (files, 545 ms) don't: they share the CPU with the sandboxes. docs/qc/phase-8-capacity.md |
| Dashboards and runbooks: sandbox start failures, Temporal backlog, DB saturation, LLM outage, LLM cost spike | **Met** | Grafana "DevGrill: platform SLOs" and "platform health"; docs/runbooks/*.md |
| ASVS L2 complete, no open SEV1/SEV2; CSP without `unsafe-inline` scripts | **Met** | docs/qc/phase-8-security.md; `e2e/csp.spec.ts` |
| 10+ playtesters finished an incident; activation and fairness feedback recorded; P0/P1 fixed | **Owner** | The kit is ready (docs/playtest). The sessions need people |

## What running it as production found

Each of these worked in dev and broke only once the app ran as built images behind a proxy. Each would have been a launch-day bug:

| Found | Cause | Fix |
|---|---|---|
| Sign-in landed on `https://0.0.0.0:3000/onboarding` | Behind Caddy, the standalone server sees its bind address in `request.url`, and redirects were built from it | Redirects use the configured public origin (`lib/site.ts`) |
| The same mistake in the proxy's CSRF check | `Origin` was compared with the request's own (internal) origin, so every write through `/api/v1` would have been refused | Compared with the public origin |
| Every rate limit was global | All browser traffic reaches the API from one address (also found by the review, F1) | The browser's address is forwarded and trusted only from the web server |
| Seeding failed in the image | It checks drill patches with `git apply` | git in the platform image |
| The worker couldn't build a drill's images | It shells out to `docker build`, and the image has no Docker CLI. Adding the CLI brought buildx's unfixed vulnerabilities into the image scan | Drill images are built at deploy time on the host (`prod-up`); in production the worker only checks them (`SANDBOX_BUILD_IMAGES=false`) |
| The worker kept rebuilding images the host had built | The content hash sorted paths without case on Windows and with case on Linux, so the same folder hashed differently | Sorted by POSIX path bytes everywhere, with a test |
| The web image build failed on this network | The office proxy re-signs TLS, and the image doesn't trust it | The proxy's CA as an optional build secret (infra/docker/README.md) |
| The delete button failed contrast in dark mode | The UI kit's `destructive` variant | A danger outline in contrast-checked tokens |

## Checks run

| Check | Result |
|---|---|
| Python lint, format, types (`ruff`, `basedpyright`) | clean |
| Unit tests | 285 passed |
| Integration tests (Postgres, Valkey, Temporal, the object store) | 177 passed |
| Web types, lint, format, copy and colour checks, unit tests | clean |
| Browser e2e, dev build | 88 passed, 2 skipped |
| Browser e2e against `prod-local` | 88 passed, 2 skipped |
| Red team (`scripts/red_team.py`) | 40 of 40 held |
| Disk limit end to end (`scripts/attempt_e2e.py disk`) | stopped 6.2 s after the writes, with its reason |
| Restore drill (`just db-drill`) | 8 s, every table identical, partitions included |
| Three drills locally with the lockdown (replica, payment provider, Ledger) | pass; CI runs all 20 on the PR |

## Owed

- **Owner:**
  - The playtest: 10+ engineers, by docs/playtest/README.md.
  - A GitHub OAuth App for https://devgrill.localhost (`PROD_GITHUB_CLIENT_ID` and `PROD_GITHUB_CLIENT_SECRET` in `.env`).
  - Your own GitHub account id in `ADMIN_GITHUB_IDS` (admin no longer goes by login).
  - Trust Caddy's root once (docs/runbooks/prod-local.md).
- **With hosting (Track H):**
  - XFS project quotas for an exact disk budget, and nftables default-deny towards the host (ADR 020).
  - A nonce on internal signed requests (review F7).
  - A read-only role for dashboards, and alerting (ADR 024).
  - The capacity test on the chosen host.
  - TTFB measured now that every page renders per request (ADR 023).
- **Backlog:**
  - Idempotency keys should match on the user, not the token (security review note).
  - A suspend action in the admin console.
