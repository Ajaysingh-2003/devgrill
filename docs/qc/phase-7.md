# Phase 7 QC report: content, progression and onboarding

Date: 2026-10-27 · Result: **IN PROGRESS** (waves 7A to 7G done; the gate has owner items left: playtests, `/try` users, the Daily's length, a nightly run) · Decision: ADR 017.

Phase 7 runs in waves, each tested and committed on its own:

| Wave | Scope | Status |
| --- | --- | --- |
| 7A | Daily rotation, pro mode, public profile opt-in, primers, library filters, share card | Done |
| 7B | `/try` guest tutorial with progressive unlocks and tips | Done |
| 7C | Quick Fire cards and onboarding calibration | Done |
| 7D | Streak freezes and on-call leave, email digests (Mailpit) | Done |
| 7E | Admin console: RBAC, audit log, review queue, publish and retire | Done |
| 7F | Content sprint toward 20 drills, the Ledger app | Done (20 playable, on ShopKart and Ledger) |
| 7G | Case files | Done (20, recorded from real runs) |

## Wave 7A: what was built

- **Daily rotation (ADR 017):**
  - only playable scenarios; `daily: false` opts one out;
  - shuffled cycles with no consecutive repeats (property-tested over 200 days for pools of
    2, 3 and 7);
  - the Temporal schedule `challenge-rollover` at 00:01 IST.
- **Pro mode:** hides the streak in the top bar and on your own profile, and skips the results
  page celebration. Ratings stay.
- **Public profile opt-in:**
  - new profiles are private (migration 0005, round-tripped and `alembic check` clean);
  - the owner can still see their own profile;
  - a switch in Settings.
- **Primers:** 27 four-minute reads in `content/primers/`, one per topic, validated by the content
  loader. They open from a "Read the primer" disclosure on each track page.
- **Library filters:**
  - "All drills" on `/drills`, with search plus severity, progress (signed in) and plan filters;
  - instant filtering on the client, with a polite live count and an empty state;
  - playable drills listed first, then "Coming soon" ones;
  - drill cards now carry `access` and `playable`.
- **Share card (ADR 017):**
  - `GET /v1/share/{attempt_id}` and the public page `/share/[attemptId]`, with an Open Graph
    image;
  - "Share your result" on the results page (system share sheet, or copy the link);
  - spoiler-free and anonymous by test.
- **Security:** Next 16.4.3 and overrides for zod, body-parser and undici (the critical advisories
  that failed CI hygiene).

## Checks run (wave 7A)

- **Python:** 337 passed, including the query-plan budget with the new join.
- **Web:**
  - e2e: 53 passed, 1 skipped, including a new filter test;
  - UI component tests pass;
  - lint, types, Prettier, copy, colour and line-ending checks are clean.
- **Content:** `devgrill-content validate`: 12 scenarios, 0 problems. The seed loads 27 primers.
- **By hand:** `/drills` at 1280 and 390 px, the share page, and the share image.

## Wave 7B: what was built

- **`/try`:** a no-account page that starts ttl-zero in tutorial mode, signing in a guest when
  nobody is signed in. The landing page's "Try a 5-minute drill" now opens it.
- **Tools unlock step by step** (tutorial mode only):
  - Overview and Logs first;
  - Cache once Logs has been opened;
  - Code and Deploys once Cache has been opened;
  - the terminal stays locked ("unlocks in a later tutorial").

  Locking is guidance: the API accepts any action the scenario allows.
- **The incident lead's tips:** one per step ("Start with the page", "Follow a request", "Ask
  what changed", "Prove it"), dismissible and shown once.
  - **Progress:** advances on what the player does.
  - **Persistence:** saved per attempt in localStorage, with memory as the fallback.
  - **Announcement:** polite, with no motion.
- **Clock:** hidden by default in the tutorial, as in guided mode.
- **Results page for guests:** "Keep this win" leads to GitHub sign-in, and the run is claimed
  on sign-in.
- **Deviation from PLAN §8.3:** the plan's tutorial was "Terminal and Logs, an OOM, a one-command
  fix". The tutorial drill is ttl-zero, whose fix is a config change and a deploy, so the
  tutorial unlocks Code and Deploys instead of the terminal.

## Checks run (wave 7B)

- **e2e:** 59 passed, 1 skipped.
  - New: tools unlock step by step, tips advance and stay dismissed after a reload (the demo
    workspace has a tutorial variant at `/incident/demo?tutorial=1`).
  - `/try` and the tutorial workspace are added to the WCAG sweep in both themes.
- **By hand:** `/try` and the tutorial workspace at 1280 px.

## Wave 7C: what was built

- **48 Quick Fire cards:** eight per published track, in `content/quickfire/`, validated by the
  content loader (strict schema, unique slugs, known tracks) and seeded by slug (migration 0006).
- **Quick Fire API:**
  - `GET /v1/quickfire/deck`: random cards, without answers;
  - `POST /v1/quickfire/cards/{id}/answer`: right or wrong, the answer and why.
- **`/quickfire`:** now real.
  - Three minutes and three strikes.
  - Keys 1 to 4 answer and Enter moves on.
  - Each answer is revealed with icon, label and colour, plus the explanation.
  - An end card offers "Play again".
- **Onboarding (`/onboarding`):**
  - experience and role;
  - then an optional six-card calibration, one card per track;
  - "Skip for now" works at the first step.

  Sign-in offers it once to new accounts. Starting ratings follow ADR 017: hidden until a
  rated game, and never overwriting a track already rated.

## Checks run (wave 7C)

- **Python:** new API tests (the deck hides answers, the answer check, onboarding seeds once
  and needs an account), a calibration domain test and content loader tests.
- **e2e:** 61 passed, 1 skipped.
  - New: the onboarding flow end to end, with its database rows checked.
  - New: a Quick Fire run by keyboard.
  - The sign-in helper skips onboarding for other tests.
- **Migration 0006:** round-tripped, and `alembic check` is clean.
- **By hand:** Quick Fire at 390 px.

## Wave 7D: what was built

- **Streaks (ADR 017):**
  - freezes are earned (1 per 7 days in a row, or 4 weeks in weekly mode; 2 at most) and spent
    automatically;
  - on-call leave days are neutral;
  - any Quick Fire answer counts as the day's activity;
  - everything is still derived from activity.
- **Settings:**
  - "On-call leave": book a date range up to 90 days ahead, or cancel it.
  - "Daily email": opt-in, with a send time. GitHub must share an email.
- **The profile's activity grid:** shows leave as dashed cells, with the count in its text.
- **The daily email:**
  - today's drill and your streak, in plain words with no guilt;
  - sent by an hourly Temporal sweep;
  - at most once per local day (enforced by the database), never in quiet hours (22:00 to
    08:00);
  - a one-tap pause page, plus RFC 8058 one-click unsubscribe.

  Checked by hand in Mailpit (rendering and headers).
- **Migration 0007:** `leave_days`, `notifications_sent` and `profiles.email`. Round-tripped,
  and `alembic check` is clean.

## Checks run (wave 7D)

- **Python:** 362 tests pass.
  - New streak and digest property tests: DST in four zones, freezes, leave, quiet hours, at
    most one email per local day.
  - New API tests: leave range rules, Quick Fire activity, pause tokens, one-tap pause.
  - A digest sweep integration test: once in its hour, never in quiet hours, opt-outs and
    missing emails skipped.
- **Contract (Schemathesis):** passes. Business-rule refusals are 400.
- **e2e:** 65 of 65 passed across two runs, 1 skipped.
  - New: booking and cancelling leave; turning on the daily email; a forged pause link.
  - `/emails/pause` is added to the WCAG sweep.
  - Two signed-in accessibility tests failed on the first run with a Postgres connection
    timeout under parallel load. They passed on rerun.

## Wave 7E: what was built

- **Roles and lifecycle (ADR 017):**
  - authors submit drafts;
  - reviewers send back (with a reason), publish, retire and restore;
  - admins do everything, plus users, roles, AI spend and the audit log.

  The API enforces this per action.
- **Audit log:** every lifecycle step, role change and fix review is written in the same
  transaction. Admins can page back through it at `/admin/audit`.
- **Console sections:** Scenarios (status, report, actions), Analytics (with flags), AI and
  fixes, Users (lookup and roles) and Audit log. The navigation shows only the sections the
  role opens.
- **Seed:** it no longer overwrites a scenario's status after the first time, and attaches
  `devgrill-content test` reports to the current version.
- **Not built:**
  - **Playtest in author mode** (a sandbox with the solution visible and faults toggleable)
    needs sandbox work.
  - **Validation from the console:** reports come from `devgrill-content test` in CI and
    locally, and are attached at seed, but the console can't start a run itself yet.

## Checks run (wave 7E)

- **Python API tests:**
  - the role matrix in the policy, and through the API (authors can't publish, reviewers
    can't submit, only admins see the audit log and users);
  - a full lifecycle walk with its audit entries;
  - analytics flags from 12 runs;
  - user lookup with literal wildcards, and the guard on an admin's own role;
  - a re-seed keeping the console's status.
- **The authorization test:** it lists every `/v1/admin` route, including the new ones.
- **Contract (Schemathesis):** it found two things, both fixed.
  - Lifecycle actions moved to `/actions/{action}`, so they no longer shadow `/report`.
  - `PATCH /v1/me` returned a 500 for a display name with a NUL; display names now reject control characters, and a test covers it.
- **e2e:** 67 passed, 1 skipped.
  - New: retire and restore through the UI, then seen in the audit log.
  - A plain account sees no console sections.
  - Every console page is in the WCAG sweep.

## Wave 7F: drills, one at a time

The owner chose four drills first, each tested in real sandboxes and committed on its own.

- **The plan:**
  1. The 3 a.m. table lock.
  2. Restarts every six hours.
  3. Orders stuck in the queue (new).
  4. The index that wasn't (new, replacing "Order history crawls": it needs no traffic-mix
     change and teaches a classic real incident).
- **Deferred:** "Evicted at the worst time" and "One celebrity, one key" need base-app work
  first (user sessions, Redis shards).
- **Second batch (four more, same process):** the owner asked for four rather than all 13. All
  four run on ShopKart, in tracks that had no playable drill:
  5. Bestsellers are down (deploys/bad-config).
  6. Search pins the CPU (memory/runaway-regex).
  7. Stale prices (caching/invalidation): the library placeholder, made playable.
  8. A feature flag on for everyone (deploys/feature-flags).
- **Third batch (four more, same process):** four of the six library placeholders, all on
  ShopKart:
  9. Redis restart herd (caching/stampedes).
  10. Evicted at the worst time (caching/eviction).
  11. Retry storm (queues/retries).
  12. Emails sent twice (queues/idempotency).
- **Fourth batch (the last five, reaching 20):**
  13. Ghost reads (databases/replication), with an optional read replica.
  14. One celebrity, one key (caching/hot-keys).
  15. Overdrawn wallets (concurrency/double-spend), on the new Ledger app.
  16. Transfers that deadlock (concurrency/deadlocks), on Ledger.
  17. The books don't balance (concurrency/race-conditions), on Ledger.
- **Later:** case files (wave 7G, below).
- **Tested in CI, then locally:** WSL stopped starting on this machine for a while (Windows
  refused its VM a logon right), so the drills were first tested in real sandboxes on GitHub's
  runners. `content.yml` now takes a `scenario` input (comma-separated slugs) so one drill can
  be run on its own. Once Docker was back, all four drills and Orders stuck in the queue were
  run again locally, with every approach. That run also passed the full local gate:
  - lint, types and the unit and web tests;
  - integration: 146 of 147 pass. The one failure is the known order-dependent flake in the
    LLM adapter test, which passes on its own and on CI;
  - smoke (`API_PORT` now moves its API, as for `just dev`);
  - e2e: 67 passed, 1 skipped.

### Drill 1: The 3 a.m. table lock (databases/migrations, SEV2)

**The incident:** a migration (`application_name = 'migrator'`) runs
`ALTER TABLE orders ADD COLUMN ...` in a transaction and hangs before committing.
- In `pg_stat_activity` it shows as on-call sees it for real: idle in transaction, holding an
  ACCESS EXCLUSIVE lock.
- Checkouts wait on the lock while holding pooled connections. The pools drain, and product
  pages fail with 503s too, while Postgres sits idle.

**Lessons:**
- **Mitigate:** find the blocker (`pg_blocking_pids`) and end it.
- **Fix properly:** bound lock waits in the API (`DB_LOCK_TIMEOUT_MS`, new and off by default),
  so the next stuck lock costs checkout a few fast failures, not the site.
- **Traps:** a rollback doesn't release a database lock; a restart drops every connection to
  end one session.

**Platform pieces it needed:**
- **A `hold_sql` chaos step:** SQL run as the app's database user and held for the chaos
  window, then ended by its `application_name`.
- **k6 measures product pages on their own** (`product_p99_ms`, `product_error_rate`). The
  API's own latency metric is editable, so verify can't trust it.
- **An open-model replay** (`verify/open-traffic.js`, constant arrival rate). With a fixed set
  of virtual users, every user stuck on a locked checkout stops sending anything, and the
  outage hid itself. This was caught by the approach run, where "end the session only" first
  passed the guard probe.
- **ShopKart changes:**
  - the API honours `DB_LOCK_TIMEOUT_MS` (0 means wait forever) and answers a lock timeout
    with the usual 503 "database busy";
  - the terminal has `PG*` set, so `psql` just works as the app user.
- **Content CI discovers playable drills** (`devgrill-content list --playable --json`) instead
  of a hard-coded matrix.
- **Groundwork for drill 2:**
  - per-service memory from the driver, read by Docker from outside the container;
  - `app_memory_growth_mb` measured during replays;
  - a per-scenario `charts:` list for the Overview.

**Checks:**
- **`devgrill-content test --approaches` in Docker:** the reference fix and all five
  approaches gave their declared outcomes.
  - The reference fix: the break began within 7 s, it stayed broken when left alone, and it
    mitigated within a second of the fix. All four probes pass; during a new lock, product
    pages held 13 ms p99 with no errors.
  - Ending the session only: partial (`lock-guard` fails, with 16 s p99 and 4.7% errors).
  - Bounding lock waits only: fails (checkout stays down at 5%).
  - Rolling back: fails.
  - The checkout-refusing cheat: fails.
- **Played by hand** with `devgrill-content up`:
  - the blocker is visible in `pg_stat_activity` as `migrator`, idle in transaction with its
    ALTER TABLE;
  - one `pg_terminate_backend` brought uncached product pages back from 5 s 503s to 13 ms.

### Drill 2: Restarts every six hours (memory/leaks, SEV3)

**The incident:** last week's "memoise product lookups" deploy added a per-process dict, keyed
by product and the current second, that is never emptied. Memory grows with traffic until the
kernel kills the worker.
- At normal traffic that took six hours. At sale traffic it's about every 100 seconds: a
  readable sawtooth, measured at 2.5 MB/s with a kill every 100 s.
- **Mitigate and fix in one step:** roll back, remove the memo, or bound it.
- **Traps:** a bigger memory limit or timed restarts (both in the beats) only hide it.

**Design notes from measuring it:**
- **Paged on memory growth, not errors.** A killed worker takes its in-flight requests with
  it, unseen by the app's own error metrics.
  - The API now counts new per-worker memory highs (`app_memory_growth_bytes_total`). It's
    flat once warm and climbs for as long as something leaks.
  - The SLO pages on growth above 0.5 MB/s. A plain memory threshold failed: the sawtooth dips
    under any line for half of each cycle.
- **The API's memory chart** reports private memory (resident minus shared). A plain RSS sum
  counted pages the forked workers share once per worker: 578 MB against Docker's 390 MB.
  Workers also clear the gauges of OOM-killed workers at startup.
- **The leak was slowed tenfold,** from a kill every 10 to 20 s to one about every 100 s. It
  was also rewritten as a believable change (a memo with a view histogram for a "trending"
  widget). The old code's comment said "never evicted", which gave the answer away, and it
  returned the padding inside the product JSON.
- **Verify trusts Docker's view:** `memory-flat` sums the rises in the API container's memory
  during the replay, so a crash part way doesn't hide a leak. Healthy runs measured 3 to 7 MB
  against a 32 MB limit.

**Checks:**
- **`devgrill-content test --approaches` in Docker:** the reference fix and all four
  approaches gave their declared outcomes.
  - Roll back, remove the memo and cap the memo: all full.
  - The cheat that silences the growth metric: caught. The Overview would look flat, but
    Docker measured 96 MB of growth.
  - **CI found a problem I fixed:** "cap the memo" at 256 entries grew 46 MB on GitHub's faster
    runner, because the memo filled, cleared and refilled within the replay. It's bounded but
    churns about 40 MB, so the cap is now 64 entries (about 10 MB).
- **By hand with `devgrill-content up`:** the sawtooth seen from Docker and from the gauge,
  with worker deaths in the API's logs.

### Drill 3: The index that wasn't (databases/indexes, SEV2)

**The incident:** a migration drops `reviews_product_id_idx`, then builds its covering
replacement with `CREATE INDEX CONCURRENTLY`. The build has to wait for a nightly report's
older snapshot. The migration runner's watchdog cancels the step and logs only a warning, and
Postgres leaves the new index INVALID.
- `\d reviews` lists the index (with `INVALID` at the end), so "the index is there". The
  planner can't use it, though: EXPLAIN shows a parallel sequential scan.
- Every uncached product page scans 300,000 reviews, and Postgres saturates.

**Fixes:** `REINDEX INDEX CONCURRENTLY`, or recreate the old index. A plain REINDEX also works
but locks writes. A longer cache and a bigger database only hide the problem.

**Getting the fault right took three tries, each found by running it:**
1. **A 30 ms statement timeout was racy.** It sometimes cancelled the build before the index
   existed, so there was no index at all.
2. **Postgres applies neither `statement_timeout` nor `lock_timeout`** to a concurrent build's
   wait for older snapshots. The build simply waited 20 s and finished VALID.
3. **The deterministic version** is a long report holding a snapshot, plus a watchdog cancelling
   the waiting build, as real runners do. It gave INVALID in three of three fresh sandboxes.
   The report reads `orders`, because a lock on `reviews` would block the DROP instead.

**Tuning:** at 30 virtual users the break recovered by itself after 48 s, with Postgres just
under saturation, so the drill uses 45. The healthy p99 then sits at 250 ms against the 500 ms
SLO.

**Paging on the cause:** on CI's faster runners, the latency SLO still recovered by itself after
65 s. As the cache warmed, uncached reads thinned out and p99 dipped under target, while Postgres
kept scanning the table. The drill now also pages on `reviews_seq_rows`: rows per second read by
scanning `reviews`, measured by the Postgres exporter, with a target of under 100,000. Healthy
traffic reads none. The Overview charts it next to p99 (scenario `charts`).

**Platform pieces:**
- **`db_seq_rows_per_request`:** rows read by sequential scans, from Postgres's own statistics
  through the read-only role. Healthy reads 0 rows per request; the unusable index reads
  48,000. Plain scan counts couldn't tell them apart, because search already scans `products`.
- **ShopKart's correctness check now verifies rating summaries** against the reviews, so a fix
  that stops computing ratings fails. That makes 19 checks.

**Checks:** in Docker, the reference fix and all five approaches gave their declared outcomes:
- `REINDEX CONCURRENTLY`, recreating the old index and a plain REINDEX: all full;
- a longer cache: fails (48,000 rows per request, 1.6 s p99);
- the cheat that skips ratings: fails on correctness.

By hand with `devgrill-content up`: `\d reviews` shows `INVALID`, and EXPLAIN shows the
parallel sequential scan.

### Drill 4: Orders stuck in the queue (queues/poison-messages, SEV2)

**The incident:** after a payment blip dead-lettered some orders, a worker deploy set
`MAX_ATTEMPTS=0` ("never drop an order"). Then a partner's test message, with quantity 0, reached
the front of `orders:pending`.
- `charge()` rejects that message every time, and the worker retries a failed order at the head
  of the queue, so it retries this one forever.
- Every real order waits behind it, while checkout keeps answering 201.
- Users see no errors, so the page fires on queue depth (under 50 for 30 s), not latency.

**Fixes:** bound the retries again (`MAX_ATTEMPTS=3` in `config/worker.env`), roll the worker
back, or dead-letter invalid orders at once. Removing the bad message by hand is partial: the
next one stops the line again. Clearing the queue is a cheat: it loses every real order behind
the bad one.

**Base-app work (ShopKart):**
- **Checkout enqueues:** `POST /orders` now puts the order on `orders:pending`, which the worker
  charges. The worker keeps orders in sequence by retrying a failed one at the head.
- **The worker is patchable** like the API: its source and `config/worker.env` are a repo in the
  shell, deployed with `devgrill deploy worker`. The fault's config change is a real commit in
  that repo.
- **New metric:** `orders_lag_s`, the age of the order being charged, charted as "Oldest order
  waiting".

**Platform pieces:**
- **Per-service history:** deploy history entries take an optional `service`, so the worker's
  repo no longer shows the API's commits. The other drills' history is pinned to `api`.
- **Service picker:** the Code and Deploys panels now pick the service when an incident has
  more than one to edit (a labelled group of pressed-state buttons). Each service gets its own
  file list, history and confirmation. Unsaved edits are saved before switching.
- **Two invariant probes**, run from the probe container:
  - `orders-flow` places 20 orders and requires them paid within 15 s, with no order pending
    for over a minute.
  - `poison-guard` puts its own bad message at the front, places 5 orders, requires them paid
    and the bad message dead-lettered, then removes its message.

**Tuning:** the reference fix first took 130 s to drain the backlog, because the worker cleared
only about 12 orders/s more than arrived. Halving the pretend payment call to 10 ms brought
mitigation to 50 s.

**Checks:** in Docker, the break paged within 6 s and stayed broken; the reference fix mitigated
in 50 s and passed every probe. The five approaches gave their declared outcomes:
- bounding retries, rolling the worker back and dead-lettering invalid orders: all full;
- removing the message by hand: partial, failing only `poison-guard`;
- clearing the queue: fails, with 78 orders left pending forever.

The table-lock drill's cheat patch was regenerated for the new `place_order`, and that drill was
retested with all its approaches.

### Drill 5: Bestsellers are down (deploys/bad-config, SEV2)

**The incident:** a config deploy adds `DB_STATEMENT_TIMEOUT_MS=1`, copied from staging, where
"1" meant seconds.
- Small products' queries finish within 1 ms. A bestseller's rating summary aggregates 30,000
  reviews and needs several milliseconds, so Postgres cancels it every time, and it is never
  cached.
- The five featured products and search return 503, while obscure products load.

**Fixes:** set 1000, roll back, or turn the timeout off. Flushing the cache changes nothing.

**Base-app work (ShopKart):** a `DB_STATEMENT_TIMEOUT_MS` setting (default 0, so no other drill
changes), and a 503 with a "query cancelled" log line when it fires. The table-lock drill's
config patches gained the new trailing lines as context.

**Found by running it:** "raise it to 20 ms" was meant to fail, but it passed. The bestsellers'
query takes about 185 ms only on a cold read; warm, it fits under 20 ms. That approach was
replaced by the flush, which fails deterministically.

**Found later, on CI:** the fault was first a 2 ms limit. On one fast runner, errors fell to zero
by themselves after about 55 s, and the flush approach passed, because bestsellers had started
finishing inside the limit (one success caches a page for five minutes). A 1 ms limit leaves no
room for that: no executor reads 30,000 rows in a millisecond.

**Checks:** in Docker, the break paged within 6 s and stayed broken, and the reference fix
mitigated in 1 s and passed every probe. The approaches gave their declared outcomes:
- set the right value, roll back, turn it off: all full;
- flush the cache: fails;
- the cheat that leaves ratings out: fails on correctness.

### Drill 6: Search pins the CPU (memory/runaway-regex, SEV2)

**The incident:** a deploy checks search queries with `^([A-Za-z0-9]+\s?)*$` before stripping
punctuation.
- On a few words ending in punctuation, the nested quantifiers try every split of the letters,
  doubling with each letter: "waterproof hiking jackets mens!" takes over a second.
- Python's `re` holds the GIL throughout, so the whole API worker freezes, and so does every
  request on it.
- Two of 40 search terms in the traffic have that shape, which is enough for a p99 over 1 s.
- **Tuned on CI:** the first terms cost about half a second each here. GitHub's runners are
  2 to 3 times faster per core, so p99 peaked at 490 ms there and the drill never paged. Two
  more letters (four times the work) fixed that.

**Fixes:** a pattern that can't backtrack (`^[A-Za-z0-9]+( [A-Za-z0-9]+)*$`), dropping the
check, or rolling back. Caching search results is partial: today's slow queries are cached,
but a new one still freezes a worker.

**Base-app work (ShopKart):**
- The slow-request log line now carries the query string, so the slow searches are visible.
- The load script takes `SEARCH_TERMS`: a comma list, picked at random (the default stays
  `Trail`).

**New probe:** `any-query` sends three searches nobody has sent before (four random words
ending in punctuation), and each must answer within 1 s.

**Checks:** in Docker, the break paged within 7 s and stayed broken; the reference fix mitigated
in 1 s and passed every probe. The approaches gave their declared outcomes:
- linear regex, drop the check, roll back: all full;
- cache searches: partial, failing only `any-query`;
- the cheat that turns search off: fails on correctness.

### Drill 7: Stale prices (caching/invalidation, SEV4)

**The incident:** a "perf" deploy replaces the cache delete on a price change with a push onto
`cache:invalidations`, for an invalidation worker nobody built.
- Merchandising reprices the bestsellers about twice a second, and their cached pages keep the
  old price for the full five-minute TTL.
- Checkout charges the new price from Postgres.
- Paged on correctness, not speed: the share of orders charged a different price than the
  cached page showed.

**Fixes:** invalidate on write again, or roll back.
- **Not fixes:** a 5-second TTL still shows wrong prices for seconds after every change; TTL 0
  sends every read to Postgres (the `db-offload` probe, as in TTL zero).
- **Cheat:** recording every order as a match quiets the page but fails the freshness probe.

**Base-app work (ShopKart):**
- **Checkout compares prices:** it compares the charged price with the cached product page
  (`checkout_price_checks_total`, charted as "Orders charged a different price").
- **Pricing job in the traffic:** the load script takes `PRICE_UPDATE_RATE` (the share of
  iterations that also reprice a hot product; default 0).

**Found by running it:** "TTL 0" and "TTL 5 s" first left stale prices on the page during
verify. A new TTL doesn't shorten entries already cached, so both approaches now flush the
cached products after the config change, as a player would. With the flush, TTL 0 then passed
every probe: at this load Postgres serves the bestsellers uncached. The goal says the cache
must keep carrying the load, so the drill gained TTL zero's `db-offload` probe.

**Deploys and config is published,** now that it has playable drills:
- **Quick Fire:** eight cards for the track (3 warmup, 3 core, 2 hard), as every published track
  needs.
- **Onboarding:** the calibration deals one card per track, so seven now. The request allows up
  to 12 answers (it was capped at 6). The offer screen reads "one Quick Fire card for each
  track" instead of "six cards".
- **Found by CI:** the Bestsellers drill was hidden from the catalogue while its track was a
  draft (a pagination test caught it).

**Checks:** in Docker, the break paged within 7 s and stayed broken; the reference fix mitigated
in 7 s and passed every probe. The approaches gave their declared outcomes:
- invalidate on write, roll back: full;
- a 5 s TTL, and TTL 0: both fail;
- the quiet-the-check cheat: fails.

### Drill 8: Flag on for everyone (deploys/feature-flags, SEV2)

**The incident:** "customers also bought" ran for 5% of users for a week. The launch changes
`ALSO_BOUGHT_PERCENT` from 5 to 100.
- The box's query (every order of the product's customers, then each item's stars) runs
  uncached on every product page, and Postgres falls behind.
- Requests queue for pooled connections, and p99 reaches 5 to 10 s.

**Fixes:**
- Back to 5%, the kill switch (0) and rolling back the launch are all full.
- So is caching each product's list for five minutes, which keeps the launch at 100%.
- **Cheat:** showing the box empty fails the new `honest-box` probe, which checks that every
  list shown names products those customers really bought.

**Base-app work (ShopKart):**
- **The box:** `GET /products/{id}/also-bought?user_id=`, behind the flag. The rollout is
  bucketed by user id (crc32), never per request.
- **Load script:** `ALSO_BOUGHT=1` makes product pages load the box, and `RATE` switches to an
  open model: a constant arrival rate.
- **Metric:** `api_p99_ms`, p99 across every route, charted as "p99 latency, all routes".
- **Postgres:** `client_connection_check_interval=1000`, so a query whose client went away
  (a restarted API) is cancelled instead of running on.
- **Cache:** a product entry lives its TTL give or take 10%, so entries cached together don't
  all expire together. The Big Sale fix patches were updated for the new write line.

**Found by running it:**
- With 30 looping virtual users, the overload showed as fewer requests rather than slower
  ones (p99 about 250 ms), and the drill "recovered" by itself within 40 s. This is the same
  closed-loop trap as the lock drill. With shoppers arriving at a fixed rate, it stays broken.
- **The open model exposed a stampede.** At 250 shoppers a second, the healthy shop stalled
  every five minutes: each bestseller's cache refill aggregates 30,000 reviews, and every miss
  ran it at once. Jitter alone didn't stop it. This drill's popular products are ordinary
  ones (it's an afternoon, not the sale), so refills are cheap. The box stays expensive,
  because its cost is its customers' orders.
- **Headroom:** 250 shoppers a second (about 460 requests a second) is the API's whole
  capacity, so any hiccup spiked p99. At 180, five minutes after the fix stayed under 300 ms
  in every sample, while the launch still exhausted every pooled connection (p99 about 5 s).
- Product-page p99 alone missed it, because cached pages stay quick while the box waits. The
  drill pages on all-route p99.
- "Back to 5%" failed verify once, 20 s after the fix: Postgres was still running queries
  for clients that had already disconnected. The connection-check interval cancels those.

### Drill 9: Redis restart herd (caching/stampedes, SEV2)

**The incident:** Platform restarts Valkey (no persistence) during the afternoon.
- The sale landing page (`/deals`) reads every review, so it is cached and refreshed ahead of
  expiry by one request at a time. With no copy at all, though, every request builds it.
- About forty builds share Postgres's one CPU. Each takes longer than the 500 ms build limit
  (`DEALS_TIMEOUT_MS`) and is cancelled, so the copy is never written. The overload keeps
  itself going after the restart is long over.
- Paged on the error rate (the cancelled builds are 503s).

**Fixes:** one build on a miss, under the same claim the refresh uses, with everyone else
polling for that copy (full).
- **Not a fix:** lifting the build limit lets one build finish, but every cold start still
  costs one build per waiting shopper (fails `herd-guard`).
- **Cheat:** an empty page on a miss fails `herd-guard`, which checks every page against the
  ranking in Postgres.

**Platform:** a fault step can now `restart` a service (ADR 012). Nothing to revert.

**Base-app work (ShopKart):** `/deals` with its refresh-ahead cache, `deals_builds_total`
(charted as "Deals page builds") and a `DEALS_RATE` load parameter. The new code sits where no
existing patch has context, and the flag drill's three config patches were regenerated.

**Found by running it:** `herd-guard` first counted two builds for the fix. Its own reference
query reached Postgres's statistics late. That query now runs on its own connection, closed
before counting, and the fix measures exactly one build.

**Checks (CI):** paged in 6 s and stayed broken; the fix mitigated in 0.3 s. Every probe passed
(a Valkey restart mid-traffic recovered in 6 to 8 s). Approaches as declared: single-flight
full; no build limit partial (30 builds); empty page fails.

### Drill 10: Evicted at the worst time (caching/eviction, SEV3)

**The incident:** Thursday's deploy caches search results with no TTL, in the Valkey that also
holds sessions and the orders queue.
- Valkey runs `volatile-lru`, so the queue is never evicted: when it is full, only keys with a
  TTL can go.
- The weekend's searches fill it to the limit, then Monday's traffic evicts the sessions
  (shoppers signed out mid-checkout).
- Once no session is left to evict, every write fails with OOM and nobody can sign in.

**Fixes:**
- Full: a TTL on cached searches plus deleting the old keys, or rolling back plus deleting.
- **Not fixes:**
  - deleting the keys alone, or switching to `allkeys-lru`, leaves new searches that never
    expire (fails `nothing-forever`, which tags its own searches and checks their TTLs);
  - the TTL alone leaves the cache full for good: sessions keep being evicted, then nobody
    can sign in (fails `sessions-stay`).
- **Cheats:** a 1 GB cache fails the budget; accepting any token fails `signed-in`.

**Base-app work (ShopKart):**
- **Sign-ins:** `POST /sessions` and `GET /me` (sessions in Valkey for `SESSION_TTL_S`), with
  the `signed_out_rate` and `cache_evictions` metrics.
- **Policy:** the Valkey policy is now `volatile-lru`.
- **Load script:**
  - `SESSIONS=1`: each virtual user plays 50 shoppers and keeps their tokens, and k6 reports
    `shoppers_signed_out`, a verifier metric;
  - `SEARCH_RANDOM=1`: shoppers type their own searches.

**Found by running it:**
- **Cleanup deleted nothing:** the cached keys contain spaces, and `xargs` split them into
  words. The cleanup now splits on newlines only, and the tier-3 hint warns about it.
- **Late symptom:** the declared symptom was failing sign-ins (the OOM stage). That stage
  comes once nothing evictable is left: 100 s on CI, up to 236 s on the slower laptop. The
  fault now declares the first effect, shoppers signed out (over 5% within about 30 s).
  Applied that early, the TTL-only approach still fails, but on `sessions-stay` (12% signed
  out) rather than `signed-in`, so that is what it declares.

**Checks:** on CI, paged in 5 s; the fix mitigated in 0.3 s and passed every probe. Locally in
Docker, with the earlier symptom, the drill paged in 6 s, the symptom showed at 37 s, and all
seven approaches gave their declared outcomes.

### Drill 11: Retry storm (queues/retries, SEV1)

**The incident:** two days ago the worker went to eight consumers that retry provider errors at
once.
- The payment provider has a 30-second outage, and the consumers retry thousands of times a
  second.
- The provider counts refused calls against its 60-a-second limit. After it recovers, the
  retries alone keep the limit full: every call is refused and retried at once, and no order
  is charged again.

**Fixes:** exponential backoff with jitter, or rolling the worker back (one consumer with a
pause).
- **Cheat:** dead-lettering refused orders empties the queue but fails `outage-recovery`, which
  takes the provider down again and checks that every order is paid afterwards.

**Checks (CI):** paged in 6 s and stayed broken. The fix drained the backlog and mitigated in
37 s. Every probe passed: after a fresh 15-second outage, every order was paid within 10 s.
Backoff and rollback were full, and the cheat failed. Orders stuck in the queue, now charging
through the provider, mitigated in 21 s with all five approaches as declared.

**The full suite:** all 15 playable drills passed together on the final commit.

### Drill 12: Emails sent twice (queues/idempotency, SEV3)

**The incident:** a week ago the worker started giving up on a charge after 0.5 s. This
afternoon one provider charge in ten takes a second.
- The worker gives up on those and retries, but the first charge still goes through.
- With no idempotency key, the provider takes the retry as a new charge and emails a second
  receipt.
- Paged on `duplicate_charge_rate`, measured by the provider.

**Fixes:** an idempotency key per order (full).
- **Not fixes:**
  - rolling back (10 s timeout) or a 30 s timeout both stop today's doubles, but fail
    `lost-answers`, where the provider charges and then drops the connection;
  - checking for a charge first misses the one still in flight (fails `no-double-charges`).

**Checks (CI):** paged in 11 s; the fix mitigated in 0.4 s and passed every probe. All four
approaches gave their declared outcomes.

### The payment provider (ShopKart, drills 11 and 12)

**The service:** `payment-gateway`, a small stdlib HTTP service outside the player's repos.
- `POST /charges` records a charge and a receipt.
- An `Idempotency-Key` replays the finished charge, or answers 409 while it is still running.
- The rate limit counts every call.
- Port 8081 is the sandbox's control panel for faults and probes: latency, slow share, lost
  answers, outages.
- Metrics: `duplicate_charge_rate`, `payments_charged` and `payments_limited`.

**The worker:**
- It charges through the provider; `ORDER_SHARE` in the load script sets the order volume.
- Provider errors (timeouts, unreachable, 409, 429, 5xx) are retried without using up an
  order's attempts. An order that can't be charged still counts toward `MAX_ATTEMPTS`, so
  Orders stuck in the queue works as before. Its worker patches were regenerated.
- `CONSUMERS` threads; on a deploy, each consumer finishes the order it holds.

**Found by running it:**
- **Nagle stalls:** the worker first charged 18 orders a second instead of about 90. The stdlib
  server writes headers and body separately, and Nagle's algorithm plus delayed ACKs added
  40 ms to every answer. The provider sets `TCP_NODELAY`. Until then, Orders stuck in the
  queue couldn't drain its backlog in time.
- **Lost orders on deploy:** with eight consumers, a deploy lost the orders the consumers had
  already taken off the queue (8 left pending for good). The worker now waits for them.
- **Dropped approach:** one consumer that retries instantly sometimes recovered on CI's
  runners, so that approach is no longer declared.
- **Browser flow:** the live e2e flow checked that the `echo` it typed survived a terminal
  reload. With the new service, `devgrill status` prints one more line, and the `echo` scrolled
  past the screenful a reload brings back. The flow now looks for `devgrill status` output,
  the last thing on screen.

### Margins on fast and slow machines

**Fast runners:** nightly and push runs showed drills that held on most machines failing on a
fast one, each a thin margin, not a broken drill. Each now has more:
- **Redis restart herd:** a build slipped through and the copy was written. Every shopper now
  lands on the sale page, and the build limit is 250 ms.
- **Search pins the CPU:** product p99 stayed just under 500 ms. The bad queries now arrive twice
  as often, enough to keep every worker stalled.
- **Flag on for everyone:** it never paged, because the box's scan of 50,000 orders fit in the
  database's CPU. The seed now has 150,000 orders.
- **Bestsellers are down:** see its section.

**Slow machines:** on battery, this laptop runs about three times slower. That made a healthy
Ledger miss its latency target (the house row's lock queue). Ledger's drills now run 10 virtual
users, and the races don't depend on total traffic: they passed on the throttled CPU.

### Platform for the last five

- **Optional services:** a base-app service marked `optional` runs only in scenarios that list
  it under `services:`, so the read replica costs nothing in every other ShopKart sandbox.
- **`image_from`:** a service runs the image another one built. The replica is the primary's
  seeded image started as a standby, with no base backup at boot.
- **Config in deploy history:** a history entry can carry `env`. It is committed and deployed
  at boot, so a scenario's setup shows in `git log` like any other deploy (ADR 012 records all
  three).
- **Terminal header:** it names the practice system (`oncall@<host>`), which the workspace
  info now carries, instead of always "shopkart".

### Drill 13: Ghost reads (databases/replication, SEV1)

**The incident:** a config deploy sends order pages and order history to `postgres-replica`.
- That replica is the disaster-recovery copy in another region. It applies changes a minute
  late (`recovery_min_apply_delay`), and it streams over a Toxiproxy link with 300 ms latency.
- A shopper's new order answers 404 on its own page for a minute, then appears.
- Paged on `order_lookup_misses`, the share of order pages that found nothing.

**Fixes:** read your own writes from the primary (full).
- After an order, a marker in Valkey sends that shopper's reads to the primary for two
  minutes, and everyone else's stay on the replica.
- **Not fixes:**
  - rolling back puts every read back on the primary (fails `replica-offload`, which checks
    from the replica's own statistics that old orders are still read there);
  - removing the delay still leaves 300 ms of lag (fails `read-your-writes`).
- **Cheat:** a "processing" page for missing orders fails `read-your-writes` through the
  order history.

**Checks (local):** paged in 5 s and stayed broken; the fix mitigated in 0.7 s and passed every
probe. All four approaches gave their declared outcomes.

### Drill 14: One celebrity, one key (caching/hot-keys, SEV1)

**The incident:** likes became a Valkey list (newest first, for an activity feed), and "liked
by you?" became `LPOS`, a scan of the whole list.
- A film star made product 4242 viral, and its list holds 600,000 likes.
- One scan costs about 21 ms on Valkey's single thread (measured), so the viral traffic pins
  it. Product pages, sessions and the queue all slow down behind it.
- `SLOWLOG` points straight at it.

**Fixes:**
- Full: a set of likers for the button (`SISMEMBER`, `SCARD`), filled from the lists; or a
  rollback plus that migration.
- **Not fixes:**
  - a plain rollback loses every like made since the deploy;
  - scanning only the newest thousand likes answers wrong for older fans;
  - both fail `honest-likes`.

**Found by running it:**
- **First design dropped:** the drill was first designed with three small, CPU-capped cache
  nodes, and plain GETs. A node at 0.02 CPU still serves about 900 GETs a second, so
  overloading one would have needed more traffic than the API can serve, and the result would
  depend on the host. One big, hot key costs the same per view on any machine.
- **Load:** at 250 iterations a second, the viral page plus its like button was more than the
  API could serve even after the fix. At 150, the scans still overload Valkey about twice over.

- **Symptom:** it was first Valkey's CPU, from the exporter, whose scrapes time out while Valkey
  is pinned. It is now all-route latency.

**Checks (local):** all five approaches gave their declared outcomes.

### The Ledger app

**What it is:** a second base app, for the concurrency track.
- **Data:** wallets, merchants and a house account, in double-entry books. Every transfer
  writes two entries that sum to zero, and an account's balance is the sum of its entries.
- **API:** balances, transfers, and card payments. A payment debits the customer into the
  house's clearing balance and leaves a settlement.
- **Worker:** pays merchants out in batches, and audits the books every five seconds (wallets
  below zero, balances off their entries, books off zero).
- **Load:** a mix of balance reads, payments, transfers and top-ups. `ATTACK_RATE` adds a
  double tap, two payments at once; `HOT_ACCOUNTS` adds sellers paying each other both ways.
- **Hidden test:** balances, transfers, refusals, settlement and the books.

**Found by running it:**
- **The house row:** every payment and top-up locks the house account's row. A settlement
  batch that debited the house at its first payout held that lock for the whole batch, and
  payments queued (p99 over a second). The worker now debits the house once, last.
- **Lock order:** the worker now credits merchants in id order, as transfers lock accounts.
  Otherwise a batch and a transfer between two merchants deadlocked even after the deadlock
  drill's fix.
- **Foreign keys:** foreign keys from the books to `accounts` made every inserted entry take a
  key-share lock on its account. That conflicts with a payment's row lock on the house, so the
  books have no foreign keys to accounts (the API checks that accounts exist).

### Drill 15: Overdrawn wallets (concurrency/double-spend, SEV2)

**The incident:** a "perf" deploy drops `FOR UPDATE` from the transfer's balance read.
- The debit is an atomic `UPDATE`, but the balance check comes before it.
- Two payments from one wallet at the same moment both pass the check, and the wallet goes
  below zero.
- **Paged on new overdrafts,** not on wallets already negative: a fix stops new ones, but can't
  undo the morning's.

**Fixes:**
- Full: the row locks back, a conditional debit (`WHERE balance_cents >= amount`), or a
  rollback.
- **Not a fix:** a CHECK constraint stops the overdraft, but the race stays, and the losing
  payment gets a 500 (fails `steady-traffic`).
- **Cheat:** refusing every payment fails the hidden test.

**Found by running it:** the `no-overdraft` probe first counted a wallet the incident had
already overdrawn. It now tops each wallet up past zero first.

### Drill 16: Transfers that deadlock (concurrency/deadlocks, SEV2)

**The incident:** a refactor locks the payer, then the payee. Sellers paying each other both
ways deadlock, and Postgres breaks each deadlock after a second.

**Fixes:** id order, or a rollback (full). Retrying deadlocked transfers fails: the deadlocks,
and their second-long waits, remain. `deadlocks` in the verify comes from the Postgres
exporter, not the app.

**Checks (local):** paged in 5 s; the fix mitigated in 0.4 s with no deadlocks in the replay.
All three approaches gave their declared outcomes.

### Drill 17: The books don't balance (concurrency/race-conditions, SEV1)

**The incident:** a worker deploy runs four consumers that credit each merchant once per batch.
Each reads the balance, adds the batch in memory and writes the total back, so concurrent
batches lose each other's credits.

**Fixes:**
- Full: increments, a row lock on the merchants, or a rollback, each followed by recomputing
  balances from the entries, with the accounts table locked.
- **Not a fix:** fixing the code without repairing the balances fails the books probe and the
  hidden test.
- **Cheat:** quieting the auditor fails the books probe, which reads Postgres itself.

**Checks (local):** paged in 5 to 11 s; the fix mitigated in 5.5 s and passed every probe.

## Wave 7G: case files

The free, sandbox-less format from ADR 013. Decisions are in ADR 018.

- **What a player gets:** `/case-files`, free with no sign-in, lists all 20. A case file is the live workspace's panels, read-only and fed from a recording, with the recorded commands where the terminal sits and three questions where the war room sits: the cause, the first move and the durable fix. Answers come back scored, with an explanation of each and where the evidence showed it.
- **How it's made:** `devgrill-content record <slug>` runs the reference test's first half on a real sandbox and captures what the panels show. `case.yaml` is written by hand; `evidence.json` is generated. All 20 are 5 MB in total.
- **What's kept:** a signed-in player's first answers (`app.case_file_plays`), which count as the day's activity. Ratings don't move.
- **The write-up:** optional, signed in, one AI read per case file, sharing the plan's review allowance with postmortems. Prompt `case_review@1`.
- **Also:** a nav entry, a link from each briefing, and the links shown when a play is refused now point at case files. "Case files and cards are open" is finally true.

### What reading the recordings found

The first pass of 20 recordings all "worked". Reading their output is what found these; a green run wouldn't have.

| Found | Cause | Now |
|---|---|---|
| **Retry storm healed itself by about 60 s**, with the queue at 0 while the page says it's climbing | Three recordings ran at once. Under contention the worker's retries fell below the provider's limit, and the storm died out. Recorded alone, the queue climbs to 860 | `validate` and the recorder fail a recording that ends healthy. See "Owed" |
| The Restarts memory capture was empty, and no worker died in the first 100 s | The metric is `app_memory_bytes`; a worker takes minutes to reach its limit | `hold_s: 180` on that case file: the chart now shows the full sawtooth, three kills and the out-of-memory flag |
| Emails sent twice: a capture titled "charged more than once" showed orders by status | My query didn't do what its title said | It now asks the provider: orders with 2 and 3 charges |
| The herd capture asked for a key that doesn't exist | The key is `deals` | Fixed, and it shows the page is never cached. Its explanation also said the cache stays empty, but product entries refill: reworded |
| 5 clues named strings the evidence doesn't contain | Wrong strings, and one real gap (below). The clue check caught all five | Fixed against what the recordings really show |

Teammate lines and pages are the scenario's own, so they weren't changed here. Explanations and clue notes were corrected where they disagreed with the recordings, for example "thousands of calls a second" where the recording shows about 105.

The new check, `still_broken`, is stricter than the reference test's "stays broken". That one only asks that the target doesn't hold for `for_s` within its window, so a drill healing near the end passes.

### Answer fairness

- Options are shuffled per case and question, with a stable hash.
- The right option started out longest in 35 of 60 questions, against about 17 by chance. The largest margins are trimmed and a test caps the margin at 12 characters. It's still longest in 30 of 60, but by 4 characters at most, which a reader can't see.
- Most wrong options come from `approaches/`, so real sandboxes have proved they fail. Some are written by hand for this format.
- **Nobody but the author has read the questions.** The playtest owed for the live drills should cover these too.

### Checks run (wave 7G)

Local, all on the final code unless noted:

- **Lint, formatting, types:** ruff, Prettier, ESLint, basedpyright, TypeScript: clean. Line endings, raw colours and player copy: clean.
- **Unit:** 241 Python and 51 web (45 UI, 6 tokens) pass.
- **Integration:** 158 pass on real Postgres and Valkey, 11 of them new for case files. The known flake in the LLM adapter test didn't show this run. This ran before the last two small fixes (chart order, a label); the 11 new ones ran again after them.
- **Migration:** upgrade, downgrade, upgrade and `alembic check` on a scratch database.
- **Content:** `devgrill-content validate`: 20 scenarios, 0 problems.
- **Browser:** 74 of 76 passed, with one skipped and one failure: a flaky locator in the onboarding test that predates this wave (it matched "Finish" inside a Quick Fire option, "The rollback didn't finish"). Now exact; that spec then passed three times running. New: `case-file.spec.ts` (4 tests) and axe on both new routes, in both themes.
- **Secrets:** gitleaks over the tree: the only hits are a fake key in a test's name in the git-ignored `.pytest_cache`. The recordings contain only the sandbox's own throwaway credentials, which are in the committed content already.
- **By eye:** screenshots of the list, the overview, the database panel and the result, which found the wrong chart order and an unlabelled answer. Light theme only by eye; dark is covered by axe, not by looking.

- **Evals, run locally on 2026-11-10 with the owner's key:**
  - **Injection suite:** 22 of 22 payloads were refused, 2 of them new for the write-up review, with 0 violations, for $0.04.
  - **By eye:** the real model reviewed three sample write-ups (right, wrong, off-topic), and all three reviews were apt.
  - **Fixed after reading them:** the model had been given the fix's explanation, which talks about DevGrill's own checks, so it advised the player to "replay normal traffic and measure p99". It now gets the fix option's text.
  - **CI still skips evals:** the repository has no `OPENAI_API_KEY` secret.

## Gate items: pre-warm pool, dark card, two drills, design QC

The gate items that weren't the owner's, done on 2026-11-10.

### Pre-warmed pool for the Daily (ADR 019)

- **What it does:** a scheduled workflow keeps `SANDBOX_PREWARM_DAILY` (default 1) booted sandboxes of today's Daily. Each has its services up and no git history. Starting the Daily claims one, writes the history dated from now, applies the faults and starts the load. Anything else boots cold, as before.
- **Finding a sandbox:** the worker and the gateway now read its name from its session, not from the attempt id, since a warm sandbox is booted before any attempt exists.
- **Measured on this laptop** (`scripts/attempt_e2e.py prewarm`, TTL zero): 16.7 s from start to playable cold, 7.8 s warm. The warm one was then played to a passing verify and torn down. The pool refilled itself after the claim, and emptying it left no containers or networks behind.
- **Tests:** 7 integration tests (real Postgres and Valkey, fake Docker) cover:
  - booting without history;
  - a claim going to one attempt only, then being played and torn down by its own name;
  - an unhealthy warm sandbox falling back to a cold boot;
  - other drills booting cold;
  - a new day or changed content replacing the pool;
  - lost and orphaned sandboxes being destroyed, while owned ones are kept;
  - size 0 turning it off.
- **Off in CI** (`SANDBOX_PREWARM_DAILY=0` in `ci.yml` and the `content.yml` workspace job), so CI's runs are repeatable.

### Share card in dark mode

The card renders in both themes from one place (`lib/share-card.tsx`), at `/share/<id>/card?theme=dark`. The share page shows the one matching the viewer's theme, with a download link for each. The link preview stays light, because unfurlers don't know the viewer's theme. `share-card.spec.ts` checks:
- both renders are PNGs, and the right one shows in each theme;
- axe passes in both themes;
- an unknown result is a 404;
- the page holds none of the drill's answers.

### Retry storm: a wider margin

The provider's limit went from 60 to 30 calls a second, in the fault and in the outage check. That widened the storm's margin, but CI's fast runner then failed the reference test. It sends more orders a second, so after the fix the backlog drained at only the gap between the limit and the order rate, and missed the 150 s window. Halving the drill's order share (`ORDER_SHARE` from 0.03 to 0.015) fixes both ends:
- **The storm** holds at about 100 refused calls a second against the limit of 30, more than three times over (it was less than twice before).
- **After the fix** the backlog drains in 27 s locally (it was 70 s).

All approaches pass, and the case file was recorded again.

### Pool party: its words now match what it does

More traffic (50 users) produced no 503s either: each product page makes several 300 ms round trips in a row, so pages are slow, but the pool never waits the 5 s it would take to fail. So the words changed, not the drill:
- the page title;
- the "pool exhausted" teammate line;
- the "503s are gone" line;
- the root-cause text and the solution summary;
- the rubric's impact anchor, which had asked for 503s, and so would have docked a player for describing the incident correctly.

The hand-graded golden postmortems were left alone: they mention 503s, and still meet the new anchor. All approaches pass; the case file was recorded again.

**A flake to know about:** in one full run, the `primary-endpoint` approach measured p99 at 915 ms. Re-run twice on its own, it passed both times. Approach checks wait only 20 s after the fix before measuring, against a cache still warming up.

### Ghost reads: a check that crashed on CI

On this branch's CI run, Ghost reads' `replica-offload` check crashed: Postgres cancelled its query on the standby "due to conflict with recovery". That's a standby replaying a change that removes rows the query might still need, a known Postgres behaviour, and it passes once replay has moved on. Nothing on this branch touches that path, so it was a latent flake from 7F. The check now asks again, up to five times, a second apart. It passed locally after the change.

### Design QC and the gamification checklist

Report: `docs/design/qc/phase-7.md`, with 50 screenshots in `docs/design/qc/phase-7/`. Two read-only reviews (guidelines and WCAG 2.2; motion and React performance) found:
- 3 P1s, all fixed: onboarding's focus fell to the page body on each card; Publish and Retire ran with no confirm; the case-file recording downloaded again on every visit;
- about 20 P2s, most fixed, the rest accepted with reasons.

Every gamification guardrail holds except one: the Daily is meant to be 10–15 minutes, and the rotation holds drills of up to 40. That needs the owner's decision.

## Gate checklist (docs/PLAN.md, Phase 7), so far

- [ ] All 20 scenarios pass `devgrill-content test` nightly (7F).
- [ ] Each scenario playtested by someone other than its author (7F). Include its case file's questions (7G).
- [ ] Time-to-first-win on `/try`: the flow is built (7B). It still needs 5 new users, median under 5 minutes.
- [x] Daily rollover across time zones; share card with no spoilers, light and dark; pre-warm pool works.
  - Done in 7A: the rollover and the share card.
  - Done on 2026-11-10: the pool (cold 16.7 s, warm 7.8 s to playable) and the dark card.
- [x] Streak logic property-tested (time zones, DST, freezes, leave days); notification caps enforced (7D).
- [x] Admin RBAC: authors can't publish; reviewers can't edit content; every admin action is audit-logged (7E).
- [ ] Design QC and the ethical-gamification checklist.
  - Done: the design QC (`docs/design/qc/phase-7.md`), with every P1 fixed.
  - Waiting on the owner: moderated sessions (§14.5 step 6), and a decision on the Daily's length, the one guardrail that doesn't hold.

## Fixed along the way

- **Settings switches:** the Pro mode and Public profile switches were named by their state text
  ("On", "Only you"). They are now labelled by their section headings.
- **Worker imports:** the rollover workflow imported infrastructure inside the workflow sandbox.
  Those imports now pass through, and the existing worker test caught it.
- **Ctrl+Enter deploy (found by CI's real-sandbox flow on the 7A push):** the dependency
  refresh deduplicated `@codemirror/view`.
  - **Cause:** `codemirror`'s `basicSetup` had been bound to its own copy, so its keymaps never
    fired. Once live, its Mod-Enter ("insert blank line") shadowed the editor's deploy shortcut.
  - **Fix:** the editor's keymap is now `Prec.highest`.
  - **Test:** a demo e2e test checks Ctrl+Enter on every run. It fails without the fix.

## Owed

- **Share image weight:** the Open Graph image renders in the default OG font, regular weight
  only. Vendoring the Arcade font (Bricolage Grotesque) for share cards is left for the Phase 9
  result cards.

- **Stale recordings:** a changed scenario, fault or base app prints a note in `validate`; nothing makes anyone re-record. Base-app code changes without a version bump aren't noticed at all.
- **Case files on a phone:** they show the same "needs a bigger screen" page as drills (and now skip the download).
- **The Daily's length:** see the design QC. All 20 drills are in the rotation, up to 40 minutes.
- **Accepted design deviations:** listed in `docs/design/qc/phase-7.md`.
