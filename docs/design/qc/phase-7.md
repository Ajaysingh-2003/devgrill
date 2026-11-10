# Design QC: Phase 7

Date: 2026-11-10. Procedure: PLAN §14.5. Screens: the library (drills, track, briefing), case files, the Daily, onboarding, the admin console and the share page.

## How it was checked

1. **Skills:** `web-design-guidelines` and `accessibility` (WCAG 2.2 AA) in one review, `review-animations` and `vercel-react-best-practices` in another, both read-only over the code. Every finding below was checked against the code before it was fixed or accepted.
2. **Screenshots:** light and dark at 1440, 1024 and 390, in `phase-7/` (50 images; `SCREENSHOTS=1`, `e2e/screenshots.spec.ts`, "phase 7"). Onboarding is light only, as a new account sees it.
3. **Token rules:**
   - `colors-check`: semantic tokens only.
   - Severity: icon, label and colour everywhere, including the warm-up link (fixed).
   - Serif: now on Field Manual headlines only (two fixes below).
4. **Keyboard:**
   - Existing: the keyboard e2e (`keyboard.spec.ts`) and the case-file e2e, which works its panels with number keys.
   - Fixed: onboarding's card keys and its focus order.
5. **Reduced motion:** nothing in scope animates except view transitions, which use the duration tokens and drop to 0 ms for both the OS and the in-app setting. The review found no `useReducedMotion()` misuse.
6. **axe:** WCAG 2.2 AA in both themes on every route above (`a11y.spec.ts`, `a11y-signed-in.spec.ts`, `share-card.spec.ts`).
7. **Moderated sessions:** not done. They need people (owner, gate item).

## Fixed

| Where | Finding | Severity | Fix |
|---|---|---|---|
| Onboarding | Pressing "Next card" removed the button, so focus fell to the page body | P1 | Focus moves to "Card N of M" on every card |
| Onboarding | Cards showed keys 1–N that did nothing | P2 | Keys 1–N pick, as on Quick Fire |
| Admin | Publish and Retire ran at once | P1 | A dialog says what players will notice; Cancel changes nothing. The e2e tests both paths |
| Admin | The dialog's error wasn't announced | P2 | `role="alert"` |
| Admin | Token counts unformatted | P2 | Grouped digits |
| Case files | Section ids held spaces, so `aria-labelledby` broke | P2 | Ids from the track slug |
| Case files | `text-heading-sm` isn't in the type scale | P2 | `text-heading-md` |
| Case file | On a phone, the whole recording downloaded behind "needs a bigger screen", and the page had no `main` | P2 | Below 1024 px: the notice, in a `main`, and no download |
| Case file | The recording was downloaded again on every visit (`no-store` on every client call) | P1 (perf) | Cached for 5 minutes with an ETag; the proxy passes `If-None-Match` on |
| Case file | Charts with no recorded data | P2 | Only metrics the recording has values for |
| Case file | Disabled buttons didn't say why | P2 | Hints linked with `aria-describedby` |
| Briefing | The story paragraph was serif (body text) | P2 | Sans |
| Briefing | Warm-up severity was text only | P2 | `SevBadge` |
| Briefing | "This incident is also a case file" | P2 | "This drill…" (docs/design/voice.md) |
| Drills | "Scenarios" next to "drills" | P2 | "Drills" throughout |
| Drills | The search placeholder | P2 | Ends with "…" |
| Daily | Serif on a control-room card | P2 | Sans heading |
| Share | Fixed three columns overflowed at 320 px | P2 | One column on a phone |
| Share | Both card images loaded | P2 | The hidden one is lazy |
| UI kit | `transition: all` on toggles | P2 | Colours only, with the duration token |
| UI kit | The tab indicator faded when switched by keyboard | P2 | Instant |
| Library | `PageTransition` inside `Suspense` on two pages | P2 | Outside, as on `/drills` |

## Accepted, with the reason

| Where | Finding | Why it stays |
|---|---|---|
| Daily | "Resets at midnight India time" isn't in the viewer's zone | The rollover is IST by product decision (ADR 017), and the server can't know the viewer's zone. Correct as written |
| Drills | Filters live in component state, not the URL | Deep links to a filtered view are a feature. Owed to the library polish backlog |
| Admin | `adminMe` is fetched by the layout and the page; AI page fetches in series | A few admin users; two small calls. Owed |
| Admin | Users search loses its query after submit; dates are sliced, not formatted | Internal tool. Owed |
| Admin | Dismissing an approach candidate has no confirm | It can be found again from the attempt; low stakes. Owed |
| Share | The card route mints a token to read a public card | Correct and cheap at this scale. A credential-less client belongs with hosting (Track H) |
| Case file | The recording isn't preloaded during hydration | The cache fix removes the repeat cost; preloading saves one round trip on the first visit only |

## Ethical gamification (PLAN §8.5 guardrails)

| Guardrail | Status | Evidence |
|---|---|---|
| Daily: no penalty for skipping | Holds | Nothing reads a missed Daily. Streaks count any activity: Quick Fire, case files, any drill |
| Daily: short (10–15 min) | **Doesn't hold** | All 20 drills are in the rotation, from 10 to 40 minutes. Owner decision, below |
| Ratings private by default; public profile opt-in | Holds | `profiles.is_public` defaults to false; the profile page shows only an opted-in profile |
| Freezes never sold | Holds | Earned only (`domain/streaks.py`, `test_freezes_are_capped`, `test_freezes_only_ever_help`); no purchase path exists |
| No guilt copy | Holds | No "don't lose", "at risk" or "you missed" in the UI or the digest; the digest says so in its docstring, and leave days "never break your streak" |
| At most 1 notification a day, quiet hours, one-tap pause | Holds | `domain/digest.py`; `test_digest_never_in_quiet_hours_or_twice`, `test_an_hourly_sweep_sends_at_most_once_per_local_day`, `test_one_tap_pause_turns_the_email_off` |
| No global speed leaderboard | Holds | No leaderboard of any kind exists. Cohorts are a data model only, with no UI yet |
| Approach comparison only after solving | Holds | `test_approaches_stay_hidden_until_resolved`; case files only show answers after you answer |
| Share cards: no PII, spoiler-free | Holds | `ShareCardOut` has nothing about the player; `test_share_card_is_public_and_spoiler_free`, `share-card.spec.ts` |
| Pro mode hides XP, streaks and leagues | Holds | Pro mode switch; the top bar, profile and debrief read it |

**Decision for the owner:** the Daily's guardrail says 10–15 minutes, but only 3 drills fit (TTL zero, Pool party, Stale prices). The rotation could keep to drills of 25 minutes or less (16 drills), or stay as it is and the guardrail be relaxed. `scenario.yaml` already has `daily: false` to take a drill out.

**Sign-off:** pending the owner's decision above. Every other guardrail holds, with the evidence listed.
