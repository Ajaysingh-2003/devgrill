# Running the playtest

**The gate (PLAN Phase 8):** 10 or more engineers each complete at least one incident on this machine; activation and fairness feedback are recorded; every P0 and P1 they find is fixed.

What's in the product for this:

- **The questions after every drill.** Players answer them on their results: was it clear, could the evidence lead to the cause, did the check judge the fix fairly, plus a note. Read them at `/admin/feedback`, worst drill first.
- **The changelog** (`/changelog`): add an entry with every build a playtester will see.
- **The privacy notice and terms** (`/privacy`, `/terms`): every player agrees to them by signing in.

## Before the first session

1. **Power:** the laptop on mains power. On battery it runs about three times slower, and drills feel broken.
2. **Start the stack:** `just prod-up`. Trust Caddy's certificate and set up the playtest's GitHub OAuth App (docs/runbooks/prod-local.md).
3. **Check it:** `just prod-e2e e2e/auth.spec.ts`, then play the tutorial yourself on https://devgrill.localhost.
4. **Watch it:** open Grafana (http://localhost:3300), dashboard "DevGrill: platform SLOs". Keep it on a second screen during sessions.
5. **Capacity:** about 4 players at once on this machine. Keep `SANDBOX_MAX_LIVE` at the capacity test's number (docs/qc/phase-8-capacity.md).

## A session (about 45 minutes)

**In person on this machine, or over a screen share where they control it.** Say this, then stay quiet:

> "It's a place to practise being on call. Think aloud as you go; there are no wrong answers, and anything confusing is the product's fault, not yours. I won't help unless you're stuck for five minutes."

| Minutes | They do | You note |
|---|---|---|
| 0–5 | Open the site cold. Sign in with their own GitHub, or try `/try` first | Do they find where to start? Time to their first drill |
| 5–25 | Play a drill at their level (the Daily, or one from the library) to the end | First stuck moment and what unstuck them. Hints used. Words they didn't understand. Anything they called unfair |
| 25–30 | Answer the three questions on their results | Did they skip them? Why? |
| 30–40 | Optional: a case file, or the write-up | |
| 40–45 | Ask the questions below | |

**Questions at the end:**

1. What did you think it was before you started? And now?
2. Was there a moment you wanted to quit? When?
3. Did the score feel fair? What would you have scored yourself?
4. Would you come back tomorrow for the Daily? What would make you?
5. Who should use this? Would you pay for the live drills?

Write each session up in `docs/playtest/sessions.md` the same day.

## Severity

| | Means | Before the next session |
|---|---|---|
| **P0** | They couldn't finish a drill: a crash, a dead end, a sandbox that never started | Fix |
| **P1** | Finished, but it was unfair or misleading: a clue that wasn't there, a check that failed a right fix, a score that contradicted what happened | Fix |
| **P2** | Confusing words, rough edges | Backlog |

Add each fix to `/changelog`, in the player's words.

## Activation

Not a form: it comes from what people did. Run against the playtest database:

```sql
-- Signed up, started a drill, finished one, came back another day.
WITH p AS (SELECT user_id, created_at FROM app.profiles WHERE created_at > '2026-11-11')
SELECT count(*) AS signed_up,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM app.attempts a WHERE a.user_id = p.user_id)) AS started,
       count(*) FILTER (WHERE EXISTS (SELECT 1 FROM app.attempts a WHERE a.user_id = p.user_id AND a.state = 'resolved')) AS solved,
       count(*) FILTER (WHERE (SELECT count(DISTINCT day) FROM app.activity_days d WHERE d.user_id = p.user_id) > 1) AS came_back
FROM p;
```

Run it from `docker exec -it devgrill-prod-postgres-1 psql -U devgrill devgrill`. Write the numbers into `docs/qc/phase-8.md` when the sessions are done.
