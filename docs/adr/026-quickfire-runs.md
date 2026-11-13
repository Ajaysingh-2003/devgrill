# 026. Quick Fire runs: the server's clock, a rating of its own, fair cards

- Status: accepted (2026-11-13)
- Deciders: owner
- Related: ADR 013 (Quick Fire is free and unlimited), ADR 015 (Glicko-2 ratings), PLAN Phase 9
  task 1, PLAN §8.3 and §10 (`/v1/quickfire/runs`)

## Context

Quick Fire is the daily habit: 30-second evidence cards that need no sandbox, so they're free
for everyone. Until now a run lived only in the browser:
- the deck came with every card at once;
- the timer and score were client state;
- a separate endpoint revealed any card's answer.

That made a run trivially cheatable, lost on refresh, and impossible to rate or share. The plan
asks for 3 and 5 minute runs, 3 strikes, a rating of its own, a share card, about 150 cards and
a phone budget (route JS ≤ 180 KB gz, INP < 200 ms, usable on 4G).

## Decision

### The server owns the run

`POST /v1/quickfire/runs` starts a run (`length` 3m or 5m, optional `track`). The server fixes
`ends_at` and deals one card, never its answer.

`POST /v1/quickfire/runs/{id}/answers` answers the card in play (by `position`). It checks the
answer, scores it, and returns:
- the result and why;
- the points earned;
- the run, with the next card or the results.

Rules:

- **Clock:** an answer counts if it arrives by `ends_at` plus 3 s of grace for the round trip.
  Later answers get `409 run_over`, and the run is finished. Clients count down from
  `ends_at`, corrected by `server_now`.
- **Retries:** sending the same answer again returns the same result. A different answer to an
  answered card gets `409 already_answered`; a card not in play gets `409 stale_card`.
- **One open run per owner:** starting a new run finishes the old one (`replaced`).
- **Unfinished runs:** a run nobody came back to is finished the next time its owner starts a
  run, opens one, or loads their stats. Leaving never dodges a rating loss.
- **Who plays:** signed-in players, or guests with the existing guest token (no account needed
  for a first taste). Guest runs aren't rated, don't count for streaks, and are deleted after
  30 days with guest attempts (ADR 022).
- **Refresh:** `GET /v1/quickfire/runs/{id}` resumes a run; the clock kept going.
- **Answer lookups:** the single-card check (`POST /v1/quickfire/cards/{id}/answer`, kept for
  onboarding calibration) now needs an account. It refuses (`409 card_in_run`) while any open
  run waits on that card. The old all-cards deck endpoint is gone.

### Points, strikes, difficulty

Pure rules in `devgrill.domain.quickfire`.

- **Points per right answer:**
  - 100 for being right;
  - up to +50 for speed: full under 5 s, falling to nothing at 20 s;
  - +10 for each right answer in a row after the second, up to +50.
- **Strikes:** the third wrong answer ends the run.
- **Card choice:** each next card is aimed at the player's Quick Fire rating, shifted by 40 per
  right answer and down by 40 per wrong one (bounded ±300), so a run settles near the player's
  level. It is the nearest card, with some randomness. Cards already in the run are never dealt
  again, and cards the player saw in the last 7 days are held back while others remain.

### A rating of its own

PLAN §9.2 sketched Quick Fire as a "pseudo-track" row in `skill_ratings`. Instead it gets its
own table, `quickfire_ratings`, which also holds `runs`, `best_3m` and `best_5m`. A fake track
would leak into every track list, mastery and calibration query.

A finished signed-in run is one Glicko-2 rating period:
- the player plays every card answered (right = 1, wrong = 0);
- each card plays the player's pre-run rating with the opposite result.

Bounds: ±150 per run for the player and ±60 for a card. Guests' answers never move card
ratings, so they can't be used to skew them.

Results show the rating change and a personal best. Public profiles show the Quick Fire rating
and bests (profiles are opt-in, ADR 017). A run counts for the day's streak.

### Sharing

`GET /v1/share/quickfire/{id}` returns a finished run's score, length and track for a public
share page and image (`/share/quickfire/{id}`, light and dark, OG preview). It never shows who
played or which cards came up. The run id is unguessable, as with drill results.

### Cards: about 150, and fair

The deck grew to 154 cards: 22 per published track (7 warm-up, 9 core and 6 hard each). Every
new card was checked by a second, independent review for technical accuracy, ambiguity and
duplicates.

That review found the old and new cards shared one flaw: the right answer was usually the
longest option, so it could be picked without reading. The content rules now enforce:
- **per card**, the right answer is at most 15% longer than the longest wrong option;
- **per file**, the right answer is the longest option in at most half the cards.

`devgrill-content validate` and the seed refuse decks that break either rule.

## Consequences

- **Positive:**
  - Runs can't be cheated by reading the page or calling the API, they survive a refresh, and
    they leave a history.
  - A rating that means something, and a share card for the growth loop.
  - The length rule keeps future cards honest without a human noticing the pattern.
- **Negative:**
  - Every answer is a round trip. A phone on a slow link waits about one RTT before seeing why.
    The next card comes back in the same response, so moving on is instant.
  - Abandoned runs stay open until their owner returns. Guests may never return; their rows go
    with the 30-day guest retention.
- **Follow-ups:**
  - Analytics events (`quickfire_run_completed`, 9H).
  - Cohort and leaderboard views (9C).

## Alternatives considered

- **Keep runs client-side and only post the final score.** Rejected: trivially forged, and no
  rating could rest on it.
- **Sign every card with its answer encrypted.** Rejected: more machinery than a server round
  trip, and the answer would still be on the device.
- **Score by right answers only.** Rejected for points, kept for the headline: the results and
  share card lead with points but always say how many were right.
