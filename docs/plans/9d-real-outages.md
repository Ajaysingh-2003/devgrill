# Wave 9D plan: Real outages

- Status: **built with one outage** (Cloudflare). The owner chose (2026-11-14) to ship 9D with it and do the other three later; see the Log.
- Replaces PLAN Phase 9 task 2 ("Weekly Outage: real-postmortem replays, weekly goal, cohort
  boards"). The owner chose an unannounced, one-off format instead of a weekly rotation.
  PLAN.md is updated when this ships.
- Becomes ADR 027 when built. The **Log** at the end records what was done and when.

## 1. In plain words

Every so often, on a day the player can't predict, the app opens with a modal: a real outage
that happened to a real company.

> **Cloudflare, 2 July 2019**
> Websites everywhere started returning 502 errors.
> Can you find out why, and fix it?
>
> [Start the drill]

- The modal names the company, the date and **the symptom only**, never the cause. Finding the
  cause is the drill.
- **Pro** players start it straight away. **Free** players see the same modal with an
  **Upgrade to play** button.
- They play it like any drill. At the end the debrief adds **What really happened**: our own
  retelling of the real story, and a link to the company's own write-up.
- A solved outage goes into the player's **Real outages** collection on their profile, and
  never pops up again.
- There is no weekly or monthly label and no countdown. Players never know when the next one
  will appear.

## 2. Decisions taken (owner, 2026-11-14)

| # | Decision |
|---|---|
| D1 | The modal appears on a **random day** per player, not on every visit and not on a schedule anyone can see |
| D2 | Just the modal: no "Later" list or inbox |
| D3 | Show the **symptom, not the cause**; the player has to find it |
| D4 | Free players see the same modal, with an **Upgrade to play** button |
| D5 | No free first outage: real outages are Pro to play |
| D6 | The first four: **Cloudflare 2019, Knight Capital 2012, GitLab 2017, Facebook 2010** |
| D7 | No weekly goal and no cohort boards in this wave (cohorts are parked: docs/plans/9c-cohorts.md) |

### Assumptions to confirm before building (my defaults)

| # | Question | Default |
|---|---|---|
| A1 | The modal has to be closable (Escape and the close button; an accessibility rule). What happens when it's closed? | It comes back on another random day. It is never lost, and never repeated the same day |
| A2 | How often? | A random 3–10 days after the last one was shown, and only while the player has outages they haven't solved |
| A3 | When does a new player first see one? | After their first finished drill and at least 3 days after signing up, so onboarding isn't interrupted |
| A4 | When a new outage is published | Everyone's next one is pulled to a random day within the following 7 days, so it isn't shown to everyone at once |
| A5 | Where it never appears | Inside a live drill, a Quick Fire run, onboarding, the admin console, marketing pages, and to guests |
| A6 | Can players find real outages in the drill library or search? | No: they are hidden until they've been shown to that player. Solved ones are in the profile collection and can be replayed |
| A7 | Case files (the free recorded version) for real outages? | None: they would give the drill away for free |
| A8 | "Upgrade to play" before billing exists | Goes to /plans, which already says Pro isn't for sale yet (ADR 025) |

## 3. Legal guardrails (from the research on 2026-11-14)

Not legal advice. An IP lawyer in India reviews this once before the public launch (Track H).

1. **Facts, not their text.**
   - Facts are free to use; a company's write-up is their copyright.
   - We write our own drill and our own retelling, with at most one or two quoted sentences, attributed.
   - We never copy their screenshots, graphs, diagrams or logos.
2. **Name, no brand.**
   - The company's name appears as plain text only: no logo, colours or fonts.
   - Every modal and reveal says: *"Based on <Company>'s public write-up. Not affiliated with or
     endorsed by <Company>."*
3. **No selling with their name.** The free modal's button says "Upgrade to play", and the line
   above it is generic ("Real outages are part of Pro"). Never "unlock <Company>'s outage".
4. **Accurate and blameless.**
   - Only what the company itself published.
   - No individual employees named (GitLab's write-up refers to an engineer; we say "an engineer").
   - No invented drama.
5. **A source record per outage:** links to the original write-up and the facts we rely on,
   kept next to the drill.
6. **Takedown in one line.** If a company objects, setting `anonymized: true` shows "A large
   CDN, July 2019" instead of the name, and hides the link. The drill stays.

## 4. The four outages

Each one is a new drill on our own practice systems (ShopKart or Ledger) that reproduces the
real **mechanism**, not the company's infrastructure. It's hard (SEV1/SEV2), around 30–45
minutes, with several services involved.

### Cloudflare, 2 July 2019: a rule pushed everywhere at once
- **Symptom shown:** websites everywhere started returning 502 errors.
- **Mechanism to rebuild:**
  - A new filter rule is pushed to every API worker at the same moment.
  - It pins every CPU, and requests time out behind the load balancer.
  - An emergency off switch for the filter exists, but it's not where the player looks first.
- **Overlap to avoid:** our drill `search-pins-the-cpu` already teaches catastrophic regex
  backtracking. This drill's lesson is different:
  - **mitigation:** use the global off switch first, then find the rule;
  - **durable fix:** stage rollouts (a canary), plus a CPU limit or timeout on rule
    evaluation.
  - The regex is the trigger, not the lesson.
- **Checks:** pages are back under target; the filter still blocks a known-bad request (a cheat
  that just removes the filter fails); a pushed rule reaches one worker before all of them.

### Knight Capital, 1 August 2012: one server missed the deploy
- **Symptom shown:** in 45 minutes the company's trading system sent millions of orders nobody
  wanted.
- **Mechanism to rebuild (Ledger):**
  - A deploy reached 7 of 8 settlement workers.
  - A feature flag that once meant "old bulk retry" was reused for the new feature. On the one
    stale worker it switches the old code back on, which sends duplicate payouts.
- **Lessons:**
  - Stop the bleeding by switching the flag off or stopping the stale worker.
  - Durable fix: make deploys all-or-nothing, delete dead code, and never reuse a flag name.
- **Overlap check:** `flag-on-for-everyone` is about a flag's rollout percentage; this one is
  about version skew and a reused flag. They are different.
- **Checks:** no duplicate payouts; every worker runs the same version; the ledger balances.

### GitLab, 31 January 2017: the backups that weren't
- **Symptom shown:** gitlab.com went down, and some recent data looked lost.
- **Mechanism to rebuild (ShopKart has a replica):**
  - Replication to the standby has broken: the WAL it needed is gone.
  - The nightly backup job "succeeds" every night but writes empty files (a version mismatch it
    ignores).
  - The player finds that the replica is stale and that every recent backup is empty.
- **The destructive part (wiping the primary) is not reproduced.** The lesson is that untested
  backups and replication aren't safety nets.
- **Fix:** rebuild the replica, make the backup job fail loudly, and run a restore test.
- **Checks:** the replica has caught up; the latest backup restores into a fresh database and
  its row counts match.

### Facebook, 23 September 2010: the fix that kept breaking it
- **Symptom shown:** Facebook was down for about 2.5 hours, its worst outage in four years.
- **Mechanism to rebuild (ShopKart):**
  - A config value in the cache is written with an invalid value.
  - Every API worker treats "invalid" as "fix it": it deletes the key and reloads from Postgres.
  - That reload sees the bad value too, so the loop never ends, and the database is flattened by
    its own clients.
- **Lessons:**
  - Mitigation: stop the loop (turn off the self-repair, or shed traffic) and correct the value
    once.
  - Fix: validate config before writing it; never let invalid cached data trigger unbounded
    database work; add a lock or backoff on refills.
- **Overlap check:** `redis-restart-herd` is an empty cache after a restart; this is a feedback
  loop caused by bad data. They are different.
- **Checks:** database load back to normal; the config is valid; an invalid value doesn't start
  the loop again (verify injects one).

Each needs the usual content work:
- scenario spec, faults, verify probes, solution;
- 3–5 alternative fixes plus cheats, with CI drill tests;
- the source record (§3.5) and the retelling (§5.3).

## 5. What gets built

### 5.1 Content and spec
- A new optional `real_outage` block in the scenario spec, with these fields:
  - `company` and `occurred_on` (date);
  - `symptom`, at most 160 characters;
  - `retelling_md` (our own words, at most about 1,500 characters);
  - `sources` (title and https URL);
  - `anonymized`, false by default, which drives the takedown.
- Validation: a real outage has `access: pro`, is hidden from listings, and its sources are
  https.
- Real-outage drills live in `content/scenarios/<track>/<slug>/` like any other.

### 5.2 Choosing who sees what, and when
Pure rules in `devgrill.domain.real_outages`, with the API storing the state.

**Data (one migration):**
- `outage_deliveries`: per player and outage, when it was first and last shown, how many
  times, and when it was solved.
- A per-player "next showing on" date.

**Rules** (A1–A5): eligible player, a due day reached, not already shown today, one or more
unsolved outages; pick the oldest unsolved one. After showing it, set the next day 3–10 days
later.

**API:**
- `GET /v1/me/outage-page` returns the outage due today, or nothing. It includes the company,
  date and symptom, and whether the player can play it, using the 9A `upgrade` flag.
- `POST /v1/me/outage-page/{slug}/shown` records that it was shown.
- Starting the drill uses the existing `POST /v1/attempts`, so the plan rules already apply.

**Hidden from:** the drill library, search, the Daily rotation, sitemaps and 9G's search
pages, until the outage has been shown to that player.

### 5.3 Screens
- **The modal:**
  - a client island in the signed-in app layout only (A5);
  - an accessible dialog: focus moves in, Escape closes, the heading is announced;
  - motion only from the existing tokens, none under reduced motion.
- **Debrief: What really happened.** Shown only once the run is over, whether solved or not:
  - our retelling;
  - the real timeline in 3–5 lines;
  - "what you did and what they did";
  - the link to the company's write-up;
  - the disclaimer.
- **Profile: Real outages**, a collection of the solved ones (company, date, time to fix and
  hints), each replayable.

## 6. Tests and checks

- **Domain:**
  - the scheduling rules: random gap, never the same day, a new player's first one, publish
    pull-in, solved never again;
  - the closed-modal rule (A1).
- **API:**
  - Pro sees "playable", free sees `upgrade`;
  - hidden from the library and search until shown;
  - the reveal only after the run ends;
  - no showing to guests, or during a live run;
  - anonymized outages hide the name and link.
- **Content:** each outage passes break, fix and verify on CI, with every alternative fix and
  cheat.
- **e2e and accessibility:**
  - a modal forced to be due (via SQL) appears;
  - free gets Upgrade, Pro starts the drill;
  - the reveal shows on the debrief;
  - axe passes on the modal, light and dark.

## 7. Build order

1. Spec block, data, rules, API, modal, debrief reveal and profile collection, end to end with
   **one** outage. Facebook 2010 first: it fits ShopKart's cache and needs no new services.
2. GitLab 2017 (the replica exists; the backup job needs adding).
3. Knight Capital 2012 (Ledger with 8 settlement workers and a stale one).
4. Cloudflare 2019 (the filter rule, a global off switch, staged rollout).
5. ADR 027, a QC section in docs/qc/phase-9.md, the changelog, and PLAN.md task 2 rewritten.

Steps 2–4 are the bulk of the work: each is a hard multi-service drill.

## 8. Risks

| Risk | Handling |
|---|---|
| A company objects | `anonymized: true` (§3.6); a lawyer's review before public launch |
| Cloudflare overlaps `search-pins-the-cpu` | The lesson is the global push and the off switch (§4). If it still feels the same once built, swap in another outage (e.g. AWS S3, February 2017: a mistyped command removed more servers than intended) |
| The modal feels pushy for free players | Shown at most once per due day, at least 3 days apart; generic upgrade wording |
| Long drills strain the laptop | Same limits as other drills (one live sandbox per player, the fleet cap) |

## Log

Record each step as it lands: date, what changed, where.

| Date | What | Where |
|---|---|---|
| 2026-11-14 | Plan written; owner decisions D1–D7 | this file |
| 2026-11-14 | Owner: rework `search-pins-the-cpu` into the Cloudflare outage, after proper research; build 9D with the defaults A1–A8 | |
| 2026-11-14 | Research: all four primary sources read in full; facts and numbers in docs/plans/9d-outage-research.md, used for the retellings | Cloudflare's 27 min / 82% (not "about 30"); Knight's loss is over $460M per the SEC order (not $440M) |
| 2026-11-14 | Platform: `real_outage` spec block, `scenarios.real_outage`, `outage_schedules` and `outage_deliveries` (migration 0013), the scheduling rules, `/v1/me/outage-page`, visibility checks on the briefing and start, `catalog.listed()` on every listing | ADR 027; `devgrill.domain.real_outages`; `routers/outages.py`; `devgrill_api/real_outages.py` |
| 2026-11-14 | Screens: the modal (native dialog), the briefing's "Rebuilt from" note, the debrief's "What really happened", the profile's "Real outages fixed" | `components/real-outage/*` |
| 2026-11-14 | Cloudflare 2019 built as `502s-everywhere`: ShopKart request filter, cart sync, the exact published regex pushed in simulate mode, the time-limit refactor in the history; fixes and checks per ADR 027. `search-pins-the-cpu` and its case file are gone | `content/scenarios/memory/502s-everywhere`, `content/faults/config/waf-rule-push` |
| 2026-11-14 | Bug found by the drill test: the filter inspected the URL-encoded query, so `%3Cscript%3E` slipped past. It now decodes first | `shopkart/api/app/main.py` |
| 2026-11-14 | Cloudflare drill passes locally: breaks in 6 s and stays broken; the reference fix recovers in under 1 s; every approach gets its declared verdict | `devgrill-content test 502s-everywhere --approaches` |
| 2026-11-14 | Owner: ship 9D with this one outage; Facebook, GitLab and Knight Capital later | |
| 2026-11-14 | Facebook 2010 started and set aside, not run in a sandbox yet: ShopKart `site_config` table, a config verifier with Facebook's error-handling flaw, `GET /delivery`, the load script's `DELIVERY`; the `config/bad-setting` fault; the `down-for-everyone` drill, with a chaos check (drop the cached setting and cut off Postgres) that only the durable fix survives | `git stash` on this machine: "9D: Facebook 2010 real outage (down-for-everyone), unfinished" |
| 2026-11-23 | PR 21's red checks, fixed locally (the owner pushes): the plans e2e test picked a Pro drill by slug and got the hidden `502s-everywhere`, so it now skips real outages. `redis-restart-herd` also fails on main's nightlies; 60 shoppers instead of 40 made even its reference fix fail locally, so it stays at 40. Its `no-build-timeout` approach now may fail the restart check, which it passes or fails by host speed (20.0 s against a 20 s limit) | `apps/web/e2e/plans.spec.ts`, `redis-restart-herd/approaches/20-no-build-timeout.yaml` |
| 2026-11-23 | Found in the nightly logs: the daily Maintenance workflow's retention sweep could never finish, because its result was typed `dict[str, object]`, which Temporal can't decode. Now `dict[str, Any]`, with a round-trip test. Separately, GitHub Actions stopped starting jobs on 19 November (account billing or spending limit), so no nightly has run since | `apps/worker/src/devgrill_worker/maintenance.py`, `apps/worker/tests/test_maintenance.py` |
| 2026-11-23 | Facebook 2010 finished as `down-for-everyone` (track caching): an admin saves free delivery as the text "499.00" where whole cents are expected; every worker's config verifier deletes the cached copy and re-reads Postgres on every request, so it stays down. Fixes: store whole cents (partial: the next database error starts the herd again); one repair at a time and keep the last good copy (full, with the value fixed); the verifier alone (fails: a deploy leaves no worker a good copy) | `content/scenarios/caching/down-for-everyone`, `content/faults/config/bad-setting`, ShopKart `app/site_config.py`, `site_config` table, `DELIVERY` in shop.js |
| 2026-11-23 | Calibration: the database-outage check first hung Postgres (a `timeout` toxic), and the reference fix recovered in 6 s, 30 s or never, since psycopg has no read timeout and hung repairs piled up. It now refuses connections (`reset_peer`), as Facebook's database errors did. Steady traffic went from 30 shoppers to 20 (p99 had reached 702 ms on a busy laptop); the break doesn't depend on load | `down-for-everyone/scenario.yaml` |
| 2026-11-23 | Facebook drill passes locally: breaks in 7 s and stays broken; the reference fix recovers in 1.4 s, and in 6 s with the cache emptied and Postgres refusing connections; every approach gets its declared verdict. Tests now mark one outage shown long ago, so the order of two outages is fixed | `devgrill-content test down-for-everyone --approaches`; `test_outages.py`, `real-outages.spec.ts` |
| 2026-12-07 | GitLab 2017 built as `six-hours-missing` (track databases): order pages read a hot standby whose link was cut while the primary took six hours of orders and rotated its WAL, so it can never catch up. Every backup is empty: the job host has no data folder, so `job.py` runs pg_dump 17 against the 18 server, `\| gzip` hides the failure, the empty file is stored as a success, and the failure mail is rejected (DMARC). The wipe of the primary is told in the reveal, never reproduced. Fixes: keep WAL (`wal_keep_size` or a slot), rebuild the standby, dump with the server's version, `pipefail`, page on failure | `content/scenarios/databases/six-hours-missing`, `content/faults/db/standby-lost-wal`; ShopKart `standby/`, `ops/` (backup store, restore test, mail, pager), `backup-job/`, `ORDER_PAGES` in shop.js |
| 2026-12-07 | Platform: a base app's optional services may now be patchable (only the shell can't be optional); a solution step may restart a service (`restart: true`), and the drill test waits for it to be healthy again. The backup job's folder is `backup-job`, because the root .gitignore ignores `backups/` | `baseapp.py`, `spec.py` (`SolutionStep`), `scenario_test.py`; tests in `test_sandbox_content.py` |
| 2026-12-07 | GitLab drill passes locally: breaks in 8 s and stays broken; the reference fix recovers in 7 s; every approach and both cheats (a padded backup; paging on every run) get their declared verdict. The fault cuts the standby's link at the proxy, not its login, since the rebuild needs that login. `ghost-reads` and `down-for-everyone` still pass with the new init.sql and shop.js | `devgrill-content test six-hours-missing --approaches` |
| 2026-12-09 | Knight Capital 2012 built as `paid-over-and-over` (track deploys, on Ledger): a payout fleet of eight hosts (one container, a supervisor and eight processes, not eight containers, to stay within this laptop). The rollout copies a release only to the hosts in its own `HOSTS` list, which lost `payout-6` a month ago "while it is rebuilt". Release 42 launches Instant payouts on the `fast` flag; release 41, still on `payout-6`, reads `fast` as "resend recent settlements every pass", without the paid check that lives in `claim()`. Rolling back to 41 makes all eight resend | `content/scenarios/deploys/paid-over-and-over`, `content/faults/ledger/instant-payouts`; Ledger `payouts/` (fleet.py, payout.py, rollout.py), `payout_flags`, `overpaid_rate` |
| 2026-12-09 | The content checker didn't apply the deploy history's config changes before checking a fix's patches, so a fix that edits a config the history changed looked broken. It now applies them first, oldest first, as the sandbox builds its repos | `devgrill_content/patchcheck.py` |
| 2026-12-09 | Knight drill passes locally: breaks in 11 s and stays broken; the reference fix (a new flag for Instant payouts, a rollout that covers every host and admits only its own release) recovers in under 1 s; every approach and the cheat get their declared verdict. After a rollback to 41, the rebuilt-host check counts 1,780 duplicate payouts, against 230 with one stale host | `devgrill-content test paid-over-and-over --approaches` |
