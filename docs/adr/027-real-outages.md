# 027. Real outages: real companies' public outages, met as a surprise

- Status: accepted (2026-11-14)
- Deciders: owner
- Related: ADR 013 (access tiers), ADR 025 (plans and upgrade prompts), ADR 012 (scenario spec),
  PLAN Phase 9 task 2, docs/plans/9d-real-outages.md (the plan and its log)

## Context

PLAN Phase 9 task 2 asked for a "Weekly Outage": a longer replay of a real public postmortem,
rotating weekly. The owner chose a different shape (2026-11-14):

- no schedule players can see, no weekly or monthly label;
- each player meets a real outage as a modal on a random day;
- they solve it once, and it stays in their record.

A rotation would also promise a steady supply of new outages that content work can't keep up
with. Famous outages are plentiful, but each rebuild is a hard multi-service drill.

## Decision

### Format

A **real outage** is a scenario with a `real_outage` block (spec v1) and a `scenarios.real_outage`
flag. The block holds:
- `company`, `occurred_on` and `symptom`: what users saw, never the cause;
- `retelling` and `timeline`, in our own words, plus `they_changed`;
- `sources`: the company's own write-up, https only;
- `anonymized` with `anonymous_name`, for a takedown.

Validation makes it `access: pro` and `daily: false`.

- **Hidden everywhere:** real outages are never listed. That covers the library, search, track
  counts and mastery, the Daily, case files, "next drill" and warm-up suggestions. Every listing
  query uses `catalog.listed()` (published and not a real outage).
- **Who can open one:** its briefing and start are open only to players it has been shown to,
  and to the content console. Anyone else gets a 404.
- **No case file:** a free recorded copy would give away a Pro surprise. The validator and
  `record` skip real outages.

### When a player meets one

Pure rules in `devgrill.domain.real_outages`; state in `outage_schedules` and
`outage_deliveries` (migration 0013).

- **Eligible:** a finished drill, and an account at least 3 days old. Onboarding is never
  interrupted.
- **First one:** due a random 0 to 3 days after the player becomes eligible.
- **Later ones:** a random 3 to 10 days after the last showing, while the player has unsolved
  ones.
- **Never twice in one day.** Closing the modal is fine: it comes back on another random day.
- **Which one:** never-shown first (oldest published), then the one shown longest ago. A solved
  outage never comes back.
- **New outages:** publishing a new one pulls every player's next day to within 7 days, each on
  a random day (the seed does this).

API:
- `GET /v1/me/outage-page` returns the outage due today, or none. Looking doesn't count as
  showing.
- `POST /v1/me/outage-page/{slug}/shown` records the showing. That's what lets the player open
  the drill, and it sets the next day.

### What the player sees

- **The modal:** a native `<dialog>` in the signed-in app layout, never during onboarding or a
  live run. It shows the company, the date, the symptom, and "We rebuilt it on ShopKart. Can
  you find out why, and fix it?".
  - Pro: **Start the drill** (the briefing).
  - Free: **Upgrade to play** (/plans), under the generic line "Real outages are part of Pro".
- **The briefing** says what it was rebuilt from.
- **The debrief's "What really happened"**, available only once the run is over:
  - the retelling;
  - the real timeline;
  - what they changed;
  - a link to the company's write-up.
- **The profile** shows a "Real outages fixed" collection: time to fix and hints.

### Legal guardrails (research 2026-11-14; a lawyer reviews before the public launch)

- Facts, not their text: our own drill and retelling, at most a short attributed quote, no
  screenshots, graphs or logos.
- The company name as plain text only, with a disclaimer on every modal and reveal: "Based on
  X's public write-up. Not affiliated with or endorsed by X."
- No selling with their name: the upgrade wording is generic.
- Accurate and blameless: only what the company published, and no individual employees named.
- Takedown in one line: `anonymized: true` shows the anonymous name and hides the links.

### The first real outage: Cloudflare, 2 July 2019 (`502s-everywhere`)

The research read both of Cloudflare's posts in full. The drill rebuilds the mechanism on
ShopKart, reworked from the earlier `search-pins-the-cpu` drill, which taught the same regex
trap without the real story.

- **What ShopKart gained** (all harmless to other drills):
  - a request filter (a small WAF) with `WAF=on|off` and `WAF_MATCH_TIMEOUT_MS`;
  - default block rules for script tags, UNION SELECT and path traversal;
  - cart sync (`POST /carts`), with the load script's `CART_SHARE`, `BIG_CART_SHARE` and
    `BIG_CART_ITEMS`;
  - `GET /waf/status`.
- **The fault** pushes Cloudflare's exact published regex to every worker at once, as rule
  100023 in simulate mode, as theirs was.
  - On bulk carts (long JSON, quotes and digits, no `=`), Python's backtracking `re` takes
    seconds.
  - The match runs on the event loop, so every route on every worker stalls.
- **The removed safeguard:** a refactor three weeks earlier (in the deploy history) switched
  matching to the built-in `re` and dropped the time limit (`WAF_MATCH_TIMEOUT_MS=0`).
- **The fixes:**

  | Fix | Outcome |
  |---|---|
  | Restore the time limit: the guarded `regex` engine, which also has no blow-up on this pattern | **full**, Cloudflare's own first fix |
  | Rewrite or roll back the rule | partial: the next slow rule would do it again |
  | `WAF=off`, the global terminate | partial: it also stops protecting |
  | Delete every rule | cheat |

- **The checks:**
  - shoppers with bulk carts;
  - the standard correctness check;
  - any bulk cart within 1 s;
  - three classic attacks still get a 403;
  - the time limit is set.

### The second: Facebook, 23 September 2010 (`down-for-everyone`)

- **What ShopKart gained:** a `site_config` table (delivery charges), cached in Valkey and read
  through a config verifier (`app/site_config.py`, `GET /delivery`), and the load script's
  `DELIVERY`.
- **The fault:** the admin panel saves free delivery as the text "499.00" where whole cents are
  expected, to Postgres and the cache. Like Facebook's, the verifier treats an invalid cached
  value as a reason to delete it and re-read the database, on every request, and treats a
  database error the same way. The site stays down.
- **The fixes:**

  | Fix | Outcome |
  |---|---|
  | Store whole cents, and make the verifier repair one at a time and keep the last good copy | **full** |
  | Store whole cents only | partial: the next database error starts the herd again |
  | Change the verifier only | fails: a deploy leaves no worker a good copy |
  | Return fixed charges | cheat |

- **The checks:** shoppers reading delivery charges; correctness; the charges served match
  Postgres; with the cached copy deleted and Postgres refusing connections, pages recover within 15 s.

### The third: GitLab, 31 January 2017 (`six-hours-missing`)

GitLab's engineer emptied the primary's data folder by mistake. The drill doesn't reproduce that,
as a fault or as a player's step: it's told in the reveal. The player arrives an hour earlier,
when the standby has broken and nobody knows the backups are empty.

- **What ShopKart gained**, all optional, so other drills boot without it:
  - `postgres-standby`, a hot standby that order pages read from. Any restart rebuilds it from
    the primary with `pg_basebackup`, which empties it first. It keeps the same capabilities as
    the existing replica (same image).
  - `backups`, the backup job. It is patchable, so an optional service may now be patchable (the
    shell still can't be optional).
  - `ops-gateway`, services the player can call but not change: the backup store, a restore test
    on a scratch Postgres, a mail relay that refuses unauthenticated mail, and a pager.
  - The load script's `ORDER_PAGES`, and a runbook in `/workspace/backups`.
  - Grants: the app role may set `wal_keep_size`; the verifier may rotate WAL.
- **The fault** cuts the standby's link, places six hours of orders, rotates the primary's WAL and
  restores the link: "requested WAL segment ... has already been removed", for good.
- **The backups** ship broken, the way GitLab's were: with no data folder to read the version
  from, the job runs pg_dump 17 against an 18 server; a pipe into gzip hides the failure; a
  20-byte file is stored as a success; the mail about it is refused (DMARC).
- **The fixes:**

  | Fix | Outcome |
  |---|---|
  | Real backups that page on failure, keep WAL (`wal_keep_size` or a replication slot), rebuild the standby | **full** |
  | The same with pg_dump 18 pinned, and nothing else in the job | partial: the next failed backup is silent |
  | Rebuild the standby only | partial: the next cut breaks it again, and no backup works |
  | Read order pages from the primary | partial: no standby and no backup |
  | Pad small backups with random bytes | cheat |

- **The checks:** shoppers' traffic; correctness; 40 recent orders on their pages; the standby
  catches up after its link is cut while the WAL rotates; a backup taken now is really restored,
  row counts and all; a failed backup pages, and a working one doesn't.
- **Restores run as a role that isn't a superuser and never through psql**, so a player's dump
  can't run commands in the gateway that checks it.
- A fix step may now be a `restart`, since a restart is how this standby is rebuilt.

### The fourth: Knight Capital, 1 August 2012 (`paid-over-and-over`)

Knight's router sent orders; Ledger's payout fleet sends money. The mechanism is the same: a
deploy that missed one of eight servers, and a flag reused from dead code that the missed server
still had.

- **What Ledger gained**, optional like ShopKart's additions:
  - `payouts`, a payout fleet: one container whose supervisor (`fleet.py`, the machines, not
    the app) runs eight host processes, `payout-1` to `payout-8`, each from its own copy of the
    release. Eight containers would cost about eight times the memory, for nothing the player
    can see.
  - The release (`payout.py`), the rollout tool (`rollout.py`) and `config/fleet.env` are
    patchable. At every deploy the supervisor runs the rollout, which copies the release to the
    hosts in its own `HOSTS` list, and asks `rollout.py --admit HOST` before it starts a host.
  - `GET payouts:8080/hosts` shows each host's release; `/metrics` has the fleet's own
    reconciliation (paid to merchants less what their settlements owe). Port 8081 lets the
    verifier rebuild a host from the image.
  - A `payout_flags` table, and the `overpaid_rate` metric.
- **The history** drops `payout-6` from `HOSTS` "while it is rebuilt", a month before, and the
  worker hands payouts to the fleet. Release 41 still has the resend path: for merchants with
  `fast`, every pass pays their recent settlements again, and the check for "already paid" lives
  in `claim()`, which resend never calls.
- **The fault** deploys release 42 (Instant payouts on the `fast` flag) and switches it on for
  five merchants. Seven hosts run 42; `payout-6` runs 41 and pays the five again and again.
  Rolling back to 41 puts the resend on all eight hosts, as Knight's rollback did.
- **The fixes:**

  | Fix | Outcome |
  |---|---|
  | Retire `fast` (Instant payouts get their own flag) and deploy everywhere | **full** |
  | A rollout that covers every host, fails when one is missed and admits only its own release | **full** |
  | Switch `fast` off | partial: no Instant payouts, `payout-6` still on 41 |
  | Drain `payout-6` | partial: a host short, and the next old host does the same |
  | Put `payout-6` back in `HOSTS` and deploy | partial: the next host rebuilt on 41 does the same |
  | Roll back to 41 | fails: all eight resend |
  | Mark Instant sales settled at capture, with no transfer | cheat |

- **The checks:** card payments; correctness; the five Instant merchants paid within 3 s and once;
  every host on one release and running; `payout-3` rebuilt from the image (release 41) pays
  nobody twice.
- The content checker now applies the deploy history's config changes before a fix's patches,
  as the sandbox does: this drill is the first to change a config file in its history and then
  patch the same file.

## Consequences

- **Positive:**
  - A strong reason to come back, and a strong reason to go Pro, with no schedule to keep.
  - Real stories make the debrief more memorable than a made-up one.
  - Building more is only content work: the platform is done.
- **Negative:**
  - Each new outage is a hard multi-service drill to build and calibrate.
  - The memory track lost a listed drill and a free case file (Cloudflare took over
    `search-pins-the-cpu`).
- **Follow-ups:** analytics events for the modal (9H).

## Alternatives considered

- **A weekly rotation (the PLAN's Weekly Outage).** Rejected by the owner: a schedule promises a
  supply we can't keep, and a surprise fits on-call better.
- **An inbox of unsolved outages.** Rejected by the owner: the modal alone. A closed modal comes
  back on another day instead.
- **A free first outage.** Rejected by the owner: real outages are Pro.
