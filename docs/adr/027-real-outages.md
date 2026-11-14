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

## Consequences

- **Positive:**
  - A strong reason to come back, and a strong reason to go Pro, with no schedule to keep.
  - Real stories make the debrief more memorable than a made-up one.
  - Building more is only content work: the platform is done.
- **Negative:**
  - Each new outage is a hard multi-service drill to build and calibrate.
  - The memory track lost a listed drill and a free case file (Cloudflare took over
    `search-pins-the-cpu`).
- **Follow-ups:** the other three outages from the plan (Facebook 2010, GitLab 2017, Knight
  Capital 2012), which the owner chose to build later; the research is in
  docs/plans/9d-outage-research.md. Analytics events for the modal (9H).

## Alternatives considered

- **A weekly rotation (the PLAN's Weekly Outage).** Rejected by the owner: a schedule promises a
  supply we can't keep, and a surprise fits on-call better.
- **An inbox of unsolved outages.** Rejected by the owner: the modal alone. A closed modal comes
  back on another day instead.
- **A free first outage.** Rejected by the owner: real outages are Pro.
