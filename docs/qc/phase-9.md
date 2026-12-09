# Phase 9 QC report: growth features, launch-ready locally (M3)

Plan: PLAN Phase 9. Built in waves; this report grows with each one.

## Wave 9A: plans without billing (PLAN task 5)

Branch `phase-9a`. Decision: ADR 025.

| What | Where |
|---|---|
| A public plans page: Free and Pro side by side, read from the enforced limits; says plainly that Pro isn't for sale yet | `/plans`, `GET /v1/plans` |
| Settings, Your plan: each allowance with what's used and when it resets, and a grant's last day | `/settings#plan`, `GET /v1/me/plan` |
| A quiet "What Pro includes" link at each refusal Pro lifts, after the free alternative and never inside a live incident | `upgrade_helps` in `devgrill.domain.entitlements`; `upgrade` on problems, the play check and refused reviews; `components/upgrade-link.tsx` |
| Admins give Pro to one user (Users) or up to 50 handles at once (Plans), until a day or open-ended, with a reason; every change is audited; expired grants read as free | `PUT /v1/admin/users/{id}/plan`, `POST /v1/admin/plans/grants`, `GET /v1/admin/plans`; `/admin/plans`; migration 0011 |

### Checks

| Check | Result |
|---|---|
| Domain: Pro is suggested only for the free plan and only where Pro's limits are really bigger | `packages/py-core/tests/test_entitlements.py` |
| API: plans data equals the enforced limits; allowances and resets; grant, take back, expiry, date limits, bulk with unknown handles, admin-only, audit entries; `upgrade` present only where it applies | `apps/api/tests/test_plans.py`, `test_attempts.py` |
| Browser: plans page; a free player sees the free alternative first, then the plans link; an admin grants a group Pro and the drill opens for them | `apps/web/e2e/plans.spec.ts` |
| WCAG 2.2 AA (axe, both themes): `/plans`, `/settings`, `/admin/plans` | `e2e/a11y.spec.ts`, `e2e/a11y-signed-in.spec.ts` |

### Gate item it feeds

"Entitlement limits enforced and tested (quota reached → honest UI, no 500s)": the refusals were
enforced and tested in Phase 3. 9A adds the honest UI around them: which limit, when it resets,
what to do now. The 3× capacity queue test is still to do (wave 9I).

### Open

- Prices stay with Track H; `ON_SALE` in `apps/api/src/devgrill_api/routers/plans.py` flips the
  page's copy when billing exists.
- Granting Pro to a whole cohort, and the `team` plan, come with cohorts (9C).

## Wave 9B: Quick Fire finished (PLAN task 1)

Branch `phase-9b`. Decision: ADR 026.

| What | Where |
|---|---|
| Server-timed runs: 3 or 5 minutes, 3 strikes, one card at a time, never the answer; a refresh resumes; late answers refused; abandoned runs finished on return | `POST/GET /v1/quickfire/runs`, `POST /v1/quickfire/runs/{id}/answers`; `devgrill.domain.quickfire`; migration 0012 |
| Points (right, quick, in a row), cards aimed at the player's level, nothing repeated in a run or within a week | `devgrill.domain.quickfire`, `repositories/quickfire.next_card` |
| Its own Glicko-2 rating and personal bests; on the profile | `quickfire_ratings`, `GET /v1/me/quickfire`, `/u/{handle}` |
| Results: why it ended, points, right answers, a new best, the rating change, and every missed card with the reason | `components/quickfire/results.tsx` |
| Share card (light and dark, link preview), score only | `/share/quickfire/{id}`, `GET /v1/share/quickfire/{id}` |
| 154 cards (22 per track: 7 warm-up, 9 core, 6 hard), independently reviewed; the right answer can't stand out by length | `content/quickfire/*.yaml`; `QuickfireCardSpec` and `QuickfireFile` rules |
| Guests play without an account (not rated; deleted after 30 days); the single-card answer check needs an account and refuses cards in an open run | `routers/quickfire.py`, `infra/privacy.py` |

### Checks

| Check | Where |
|---|---|
| Domain: clock and grace, points, streak bonus, strikes, difficulty steering, rating bounds | `packages/py-core/tests/test_quickfire_domain.py` |
| Card rules: the answer-length rules, per card and per deck | `packages/py-core/tests/test_quickfire_cards.py` |
| API: guest run to three strikes; signed-in run scores, rates once, keeps a best, shares, shows on the profile; retries, stale and late answers; ownership; replaced runs; the answer-lookup guard | `apps/api/tests/test_quickfire_runs.py` |
| Browser on a phone viewport (390×844, touch): guest run, signed-in run with results and share card, axe on the run page, no sideways scroll | `apps/web/e2e/quickfire.spec.ts` |
| Phase gate, emulated (4× CPU, 1.6 Mbps with 150 ms RTT): route JS ≤ 180 KB gz, INP < 200 ms, first card shows | `apps/web/e2e/quickfire.spec.ts` ("the phone budget") |

The gate asks for a real mid-range Android over the LAN. The e2e test emulates it in Chromium. The check on a real phone is the owner's (docs/playtest).

## Wave 9D: real outages (PLAN task 2, as changed by the owner)

Branch `phase-9d`. Decision: ADR 027. Plan and log: docs/plans/9d-real-outages.md. Research:
docs/plans/9d-outage-research.md.

| What | Where |
|---|---|
| A real outage is a scenario with a `real_outage` block (company, date, symptom, retelling, timeline, what they changed, sources, takedown); Pro only, out of the Daily | `RealOutageSpec`, `scenarios.real_outage`, migration 0013 |
| Never listed: library, search, track counts and mastery, the Daily, case files, next-drill and warm-up suggestions (`catalog.listed()`); the briefing and start open only once it has been shown to the player | `repositories/catalog.py`, `devgrill_api/real_outages.py` |
| Shown as a modal on a random day: after a finished drill and 3 days, then every 3 to 10 days, never twice a day, never-shown first, solved never again; a new outage reaches everyone within a week | `devgrill.domain.real_outages`, `outage_schedules`, `outage_deliveries`, `/v1/me/outage-page` |
| The modal (Pro: start; free: upgrade), the briefing's "Rebuilt from" note, the debrief's "What really happened", the profile's collection; a disclaimer on each | `components/real-outage/*` |
| Cloudflare, 2 July 2019, rebuilt as `502s-everywhere` (replaces `search-pins-the-cpu`): ShopKart request filter with the exact published regex pushed in simulate mode, the removed time limit, cart sync | `content/scenarios/memory/502s-everywhere`, `content/faults/config/waf-rule-push` |
| Facebook, 23 September 2010, rebuilt as `down-for-everyone`: an invalid setting saved by the admin panel, and a config verifier that deletes the cached copy and re-reads Postgres on every request | `content/scenarios/caching/down-for-everyone`, `content/faults/config/bad-setting`, ShopKart `app/site_config.py` |
| GitLab, 31 January 2017, rebuilt as `six-hours-missing`: a standby whose WAL the primary has already removed, and nightly backups that are empty (wrong pg_dump, a pipe that hides it, mail refused). The wipe is told, never reproduced | `content/scenarios/databases/six-hours-missing`, `content/faults/db/standby-lost-wal`, ShopKart `standby/`, `backup-job/`, `ops/` |
| Knight Capital, 1 August 2012, rebuilt as `paid-over-and-over`: a payout fleet of eight hosts where the rollout missed one, and Instant payouts on a flag that the missed host's old release reads as "resend every pass". Rolling back makes all eight resend | `content/scenarios/deploys/paid-over-and-over`, `content/faults/ledger/instant-payouts`, Ledger `payouts/`, `payout_flags` |
| Optional services may be patchable; a fix step may be a restart | `sandbox/baseapp.py`, `domain/spec.py`, `test_sandbox_content.py` |
| The content checker applies the deploy history's config changes before a fix's patches, as the sandbox does | `devgrill_content/patchcheck.py` |

### Checks

| Check | Result |
|---|---|
| Scheduling and wording rules | `packages/py-core/tests/test_real_outages.py` |
| API: hidden everywhere; the modal waits for a ready player and a due day; free gets upgrade, Pro plays; the reveal only on the debrief; the collection; console access | `apps/api/tests/test_outages.py` |
| Browser: the modal (axe, Escape, not twice a day), Pro starts it, hidden from the library | `apps/web/e2e/real-outages.spec.ts` |
| Drill (local sandbox, on battery): breaks in 6 s and stays broken; the reference fix recovers in under 1 s; every probe passes; every approach gets its declared verdict | `devgrill-content test 502s-everywhere --approaches` |
| Drill (local sandbox, mains power): breaks in 7 s and stays broken; the reference fix recovers in 1.4 s, and in 6 s with the cache emptied and Postgres refusing connections; every approach gets its declared verdict | `devgrill-content test down-for-everyone --approaches` |
| Drill (local sandbox, mains power): breaks in 8 s and stays broken; the reference fix (backup job, keep WAL, rebuild the standby) recovers in 7 s; after a cut link the standby catches up in 2 s; the newest backup restores every row; a failed backup pages; every approach and both cheats get their declared verdict | `devgrill-content test six-hours-missing --approaches`; `ghost-reads` and `down-for-everyone` rerun clean |
| Drill (local sandbox, on battery): breaks in 11 s and stays broken; the reference fix (a new flag for Instant payouts, a rollout that covers every host and admits only its own release) recovers in under 1 s; Instant payouts land within 3 s and once; one release on all eight hosts; a host rebuilt on release 41 pays nobody twice; every approach and the cheat get their declared verdict | `devgrill-content test paid-over-and-over --approaches`; `books-dont-balance` reruns clean |

### Open

- Facebook, GitLab, Knight Capital and the PR 21 fixes are local only: not yet run on CI, because GitHub Actions stopped starting jobs on 19 November (account billing or spending limit). The nightly content workflow, which used up December's minutes in a week, is disabled on GitHub (2026-12-07) until CI is reorganised.
- An unrelated security advisory for opentelemetry-api 1.45.1 (CVE-2026-126360) failed the audit on this PR; OpenTelemetry moved to 1.45.2 / 0.66b2.
- An IP lawyer in India reviews the format before the public launch (Track H).
