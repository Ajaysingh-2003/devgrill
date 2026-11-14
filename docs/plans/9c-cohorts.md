# Wave 9C plan: Cohorts (parked)

- Status: **parked** (2026-11-14). The owner wants to come back to it later. Nothing is built
  apart from the empty `cohorts` and `cohort_members` tables from Phase 2.
- PLAN Phase 9 task 3: "Cohorts: invite codes, cohort leaderboards (per-scenario segments),
  cohort admin (for colleges and bootcamps)".

## What the owner said

- Free players creating cohorts freely felt wrong: anyone could. Bigger cohorts are for Pro.
- If free players can create them at all: **at most 5 cohorts, 20 members each**.
- Teachers and institutions who want more cohorts or more members need Pro.
- Open question from the owner: can members be free players, or only Pro? Answer given: any
  signed-in player can be a member; see "Three separate things" below.

## Three separate things (the key to the design)

| | What | Who pays |
|---|---|---|
| Owning cohorts | Creating and running groups | The owner's plan sets how many and how big |
| Being a member | Joining with an invite code | Free for anyone signed in, on any plan |
| Sponsored Pro | A cohort gives its members Pro (a college buying a semester) | The institution: an admin grant now, billing later |

## Draft limits

| | Free | Pro | Institution (set by an admin) |
|---|---|---|---|
| Cohorts owned | 5 | 20 (to confirm) | as set |
| Members per cohort | 20 | 200 (to confirm) | as set |
| Co-admins | 1 | 5 | as set |
| Teacher dashboard and CSV export | no | yes | yes |
| Sponsor Pro for members | no | no | yes |

If the owner's Pro lapses, existing cohorts keep working and stop accepting new members while
they're over the free limits. Nothing is deleted.

## The rest of the draft

**Roles:**
- owner (one, can hand over);
- co-admin;
- member.

**Invites:**
- rotating codes, with an optional expiry or maximum uses;
- the join screen explains what members can see;
- members can be removed or blocked.

**Boards:**
- a weekly board, resetting Monday 00:00 IST;
- per-drill "In your cohort" times, counting first attempts only;
- never write-ups, plan or email.

**Teacher dashboard:**
- activity, completion per track, inactive members;
- a CSV export.

**Sponsored Pro:**
- an admin sets "cohort X: Pro until a date, up to N seats";
- a player's plan becomes the best of their own plan, any manual grant, and any active
  sponsorship.

**Out of scope:** assignments with deadlines, approval mode, single sign-on, hiring mode.

## Open decisions (when 9C resumes)

1. Pro limits: 20 cohorts of 200 members?
2. Weekly board: ranked by a cohort score, or an unranked activity list?
3. Sponsored Pro: a seat cap, or the whole cohort until a date?
4. Approval mode: later, or in 9C?
5. Assignments for teachers: later, or in 9C?

## Log

| Date | What |
|---|---|
| 2026-11-14 | Plan drafted and parked at the owner's request |
