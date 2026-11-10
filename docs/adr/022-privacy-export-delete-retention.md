# 022. Privacy: export, delete and retention

- Status: accepted (2026-11-10)
- Deciders: owner
- Related: ADR 011 (data design, two schemas), ADR 021 (partitions), PLAN Phase 8 (task 5)

## Context

Before 10 to 20 playtesters sign in on this machine, DevGrill has to do what India's DPDP Act 2023 and GDPR expect of anyone holding personal data:

- say what it keeps, why and for how long;
- give a copy on request;
- erase on request;
- not keep things longer than it needs.

The data is split across:

- **The app schema:** profiles, attempts and everything under them.
- **Better Auth's `auth` schema:** the sign-in. The app never writes to it (ADR 011).
- **The object store:** terminal recordings.
- **Langfuse:** AI traces, when tracing is on.

## Decision

### What belongs to a user is read from the schema

`devgrill.infra.privacy.owned_tables()` walks the foreign keys:

- **Directly owned:** a table with a `CASCADE` key to `profiles`.
- **Owned through a parent:** a table with a `CASCADE` key to a table the user owns (an attempt's events, a verify run's probe results).
- **A table's own user column wins over a path through another table.** Asha's cohort is hers, but Bo's membership of it is not.
- **`llm_calls`** is linked by a `SET NULL` key (usage records outlive the user, unlinked). It is also exported, because it is about them.

A test fails if a table cascades from a user's data but isn't covered, so a new table can't be forgotten.

### Export: Settings > "Download my data"

`GET /v1/me/export` returns one JSON file: every owned table's rows, with internal secrets left out (`guest_token_hash`). An `elsewhere` section names what isn't in the file and where it is (the sign-in, recordings, traces). It is rate-limited to 5 an hour.

### Delete: Settings > "Delete my account"

Better Auth's `deleteUser` runs the deletion:

1. **Recent sign-in required:** Better Auth refuses unless the session was created in the last day. A borrowed or long-open session can't delete an account. The player is asked to sign in again.
2. **App data first:** its `beforeDelete` hook calls the API's HMAC-signed `POST /internal/users/delete`. That deletes the user's recordings from the object store, then the profile, which every owned table cascades from.
3. **Sign-in only if that worked:** if a recording can't be deleted, the API answers 503 and the transaction rolls back. The hook then throws, Better Auth keeps the sign-in, and nothing is half-deleted. The player can simply try again.
4. **The sign-in goes last:** Better Auth deletes the user, its sessions and the cookie.

Typing the handle confirms the deletion, and an AI trace expires with Langfuse's 30-day retention.

### Retention: the daily maintenance run (03:15 IST)

| What | Kept | How |
|---|---|---|
| A guest's attempts | 30 days (the guest token's life: after it, nobody can claim them) | deleted with everything under them |
| Terminal recordings | 90 days | the object first, then its row |
| An attempt's timeline (`attempt_events`) | 13 months (395 days) | whole months dropped (ADR 021); the score and debrief stay |
| AI usage records (`llm_calls`, no content) | 13 months | deleted |
| Digest emails sent | 90 days | deleted |
| Rate-limit counters (IP) | their window (at most an hour) | Valkey expiry |
| AI traces (Langfuse) | 30 days | Langfuse's own retention (owner setting) |

The periods live in `privacy.Retention` and are quoted in the privacy notice (`/privacy`). The notice and terms (`/terms`) are drafts for the playtest, reviewed before the public launch.

## Consequences

- **Positive:**
  - A player can see and remove everything, without asking anyone.
  - New tables are covered by default.
  - Nothing grows forever.
- **Negative:**
  - **Old debriefs lose their replay:** the timeline goes after 13 months.
  - **The audit log keeps an admin's actions** (with `actor_id` set to null) after they delete their account. Admins are the team, and the log is for security.
  - **Better Auth's expired session rows** are left for Better Auth to clean up. The app doesn't write the `auth` schema.
- **Not done:**
  - A named grievance officer and contact address: they come with the public launch (Track H).
