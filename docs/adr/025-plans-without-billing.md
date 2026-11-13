# 025. Plans without billing: the plans page, upgrade prompts and admin grants

- Status: accepted (2026-11-13)
- Deciders: owner
- Related: ADR 013 (access tiers and the sandbox budget), PLAN Phase 9 task 5, Track H

## Context

ADR 013 set the plans and their limits, and the server has enforced them since Phase 3. What
was missing is everything a player sees around them:

- what each plan includes;
- why a start or a review was refused, and what would change it;
- a way to give Pro to founders, playtesters and cohorts, since nothing can be bought until
  billing (Track H).

The plan also asks for "no dark patterns". In practice that means:

- no fake scarcity or countdowns;
- no shaming wording on the way out;
- upsells don't replace the free option;
- prices and terms are never hidden.

## Decision

### One source for the numbers

`GET /v1/plans` (public) and `GET /v1/me/plan` (signed in) serialize
`devgrill.domain.entitlements.DEFAULT_LIMITS`, the same values that `POST /v1/attempts`,
teammate replies, nudges and reviews check. The plans page and the Settings meters can't drift
from enforcement. `budgeted` (the operator's daily free budget) is left out of the public
shape; the page says in words that free play can pause when the shared daily limit is used.

`/me/plan` returns each allowance (plays, practice minutes, teammate replies, write-up reviews)
with what's used in its current period and when it resets (midnight IST, Monday for weeks).
`/me/usage` stays as it is for the profile page.

### When Pro is mentioned

`upgrade_helps(tier, refusal)` in the domain decides. It is true only:

- for the free plan, because guests are asked to sign in first and Pro and team never see a
  prompt;
- for refusals Pro actually lifts: `upgrade_required`, `quota_exceeded`, `budget_paused`,
  `ai_allowance`, `reviews_not_in_plan`.

A domain test checks each one against Pro's limits. One live drill at a time
(`active_attempt_exists`) and fleet `capacity` are the same on every plan, so they never
mention Pro.

The flag travels as:

- an RFC 9457 extension member, `upgrade: true`, on the refusal's problem+json;
- `upgrade` on the play check (`GET /v1/scenarios/{slug}/play`);
- `upgrade` on a postmortem review that was refused for the allowance.

The web shows one component, `UpgradeLink`: a quiet "What Pro includes" link to `/plans`.

- It always comes **after** the free alternative ("Read the free case files"), never instead of
  it, and is never the primary button.
- **There is no prompt inside a live incident.** The workspace stays calm under pressure, so
  the teammate-reply limit there stays a factual line. The debrief and case files can link.
- The plans page says Pro isn't for sale yet, and that it's given to playtesters and cohorts
  during the beta. There's no price, no "buy" button and no card form until Track H.
  `ON_SALE` in `routers/plans.py` turns that copy around when billing exists.

### Grants

An admin (`manage_users`) gives a plan through:

- `PUT /admin/users/{id}/plan` for one user;
- `POST /admin/plans/grants` for up to 50 handles at once, such as a playtest group.

`GET /admin/plans` lists every grant. The console has a Plans page, and a plan editor on Users.

- A grant is `pro` until the end of a chosen day (India time), or open-ended. `free` takes it
  away. `team` waits for cohorts (wave 9C).
- A grant needs a reason (`note`, at most 200 characters). The last day can't be in the past
  or more than two years out.
- `entitlements` gains `granted_by` (`SET NULL` when that admin's account is deleted), `note`
  and `updated_at` (migration 0011).
- Each change is written to the audit log in the same transaction: `user.plan`, with from, to
  and the note.
- An expired grant reads as free everywhere: the same `plans.effective` rule as before. The
  row is kept, so who gave it and why stay readable; the admin list marks it "Ended".
- The bulk form only grants to handles that have signed in. Handles without a profile are
  listed back unchanged, so nothing is pre-granted to an account someone else could register.

## Consequences

- **Positive:**
  - Players see the real limits and when they reset, and a refusal always says what to do now.
  - Playtesters and cohorts can get Pro today, with a paper trail.
  - When billing arrives, it only has to write `entitlements` rows; everything that reads them
    exists already.
- **Negative:**
  - The upgrade link leads to a page that can't sell anything yet. The copy says so plainly.
  - No reminder before a grant ends. The plan shows its last day in Settings; a reminder can come
    with billing.
- **Follow-ups:**
  - 9C: grant Pro to a whole cohort, and the `team` plan.
  - 9H: analytics events for the plans page and upgrade-link clicks.
  - Track H: prices, the providers, `ON_SALE`.

## Alternatives considered

- **Hard-code the plan table in the web app.** Rejected: it would drift from the enforced limits
  the first time ADR 013's numbers change.
- **Show a price now (the ADR 013 direction, about ₹249 a month).** Rejected: showing a price
  for something that can't be bought is misleading, and pricing is decided in Track H.
- **A redeem-code flow for playtesters.** Deferred: cohort invite codes (9C) cover it. Until
  then an admin grants by handle.
