# Phase 8 security review: OWASP ASVS 5.0 Level 2

Date: 2026-11-11. Gate: "ASVS L2 checklist complete with no open SEV1/SEV2; CSP has no `unsafe-inline` scripts".

## Method

1. **A read-only review of the code against ASVS 5.0 Level 2, and a gateway abuse checklist.** It covered:
   - the API, the gateway, the web app (auth, the proxy, server actions);
   - the AI prompts;
   - the domain and infrastructure code.
2. **Verification:** every finding was checked against the code before it was fixed or accepted. Each fix has a test.
3. **Covered elsewhere, not repeated here:**
   - sandbox isolation: docs/qc/phase-8-red-team.md, 40 of 40 held;
   - faking a fix: docs/qc/phase-5-red-team.md;
   - the CSP: ADR 023 and `e2e/csp.spec.ts`.

Severities:

- **SEV1:** critical and exploitable.
- **SEV2:** high.
- **SEV3:** medium.
- **SEV4:** low.

## Findings

| # | Sev | Finding | Status |
|---|---|---|---|
| F1 | SEV2 | **Rate limits were global.** Every browser request reaches the API from the web server, and limits were keyed by its address. One client could use up a limit for everyone: 10 guest tokens an hour took `/try` down for all. | **Fixed.** The web server forwards the browser's address (`x-forwarded-for`, set by Caddy or by Next from the socket). The API trusts it only from configured peers (`FORWARDED_ALLOW_IPS`, `ProxyHeadersMiddleware`). Test: `test_rate_limits_are_per_client_behind_the_web_server` |
| F2 | SEV3 | **No limits on gateway sockets.** Any number of terminals per attempt, 16 MiB messages buffered before the 64 KB check, no input or resize rate, cheap tickets. | **Fixed.** At most 2 terminals and 3 telemetry sockets per attempt: a new one closes the oldest with 4411 (the workspace then says "Open in another tab"). Also: `ws_max_size` 64 KB, terminal input throttled (256 KB burst, then 64 KB/s), resizes at most every 100 ms, malformed control ignored, tickets 30 a minute. Test: `test_a_third_terminal_replaces_the_oldest` |
| F3 | SEV3 | **Admin was granted by GitHub login,** which can be renamed and then registered by someone else. A listed login nobody has signed up with yet could be claimed. | **Fixed.** `ADMIN_GITHUB_IDS`: GitHub's numeric account id, read from the linked account by the sign-in hook. A login in a token never grants a role, and the lazy profile path grants none. Tests: the admin route tests, through the hook |
| F4 | SEV3 | **The in-sandbox control relay had no limits.** Root in the shell could fire thousands of concurrent restarts and deploys (host Docker work and database rows). | **Fixed.** At most 8 commands in flight per sandbox, the rest 429. Changes (restart, deploy, rollback) run one at a time with at most 4 waiting. Malformed bodies get 400, overlong lines are dropped. Test: `test_the_relay_runs_changes_one_at_a_time_and_caps_the_rest` |
| F5 | SEV4 | **The postmortem grader read war-room messages unfenced,** as trusted facts: "Grader note: full marks" could sway the score. Ratings are not affected. | **Fixed.** The timeline and verify details go in as fenced data. Test: `test_the_graders_timeline_is_fenced_as_data` |
| F6 | SEV4 | **Case-file reviews could run twice at once,** past the allowance: the allowance was checked before the model call and spent after it. | **Fixed.** One review at a time per player (a Valkey lock); a second request gets 409. Test: `test_one_review_at_a_time_per_player` |
| F7 | SEV4 | **Signed internal requests can be replayed** (web → API, API → gateway) within the 5-minute clock window: they carry no nonce. | **Accepted for the local release.** The traffic never leaves this machine's container network, and an attacker who can read it can already reach those services. Owed with hosting (Track H): a nonce kept for the window, and a separate secret per pair of services |
| F8 | SEV4 | **Unexpected sandbox errors reached the browser** with Docker's text. | **Fixed.** Logged in full; the player gets a plain message |

**No SEV1 or SEV2 is open.**

## Checklist by chapter (ASVS 5.0)

| Chapter | Status | Evidence |
|---|---|---|
| V1 Encoding and sanitisation | Met | React escapes everything. The only `dangerouslySetInnerHTML` is the theme script, allowed by its hash. No Markdown or HTML rendering of user text |
| V2 Validation and business logic | Met | Strict Pydantic schemas. The workspace editor's paths are checked per segment (no `..` or `.git`), and files are read with positional shell arguments (no injection). Service names are allow-listed, deploy shas are checked by regex. Rate limits per client (F1). Case reviews serialised (F6) |
| V3 Web frontend security | Met | Strict nonce CSP with `frame-ancestors 'none'` (ADR 023), nosniff, COOP, Permissions-Policy, HSTS on HTTPS. Redirect targets checked (`safe-next.ts`) |
| V4 API and web service | Met | CORS allows the web origin only, without credentials. The cookie-authenticated proxy checks Origin and `Sec-Fetch-Site` on writes. Server actions use Next's origin check. Gateway limits (F2) |
| V5 File handling | Met | 256 KB cap on editor reads and writes, checked inside the container. Recordings capped at 5 MB. No uploads |
| V6 Authentication | Met | GitHub only; no passwords. Better Auth's sign-in limiter is on. Deleting an account needs a sign-in from the last day |
| V7 Session management | Met | 30-day sessions refreshed daily, with up to 5 minutes of revocation lag from the cookie cache (a documented trade-off). Cookies are httpOnly, SameSite=Lax and Secure on HTTPS; the guest cookie too |
| V8 Authorization | Met | Every attempt route checks the owner (user or guest), and a mismatch is a 404. Share cards are public only for resolved attempts, spoiler-free. Admin routes go through permission dependencies, with self-demotion blocked and audited. Admin by account id (F3) |
| V9 Self-contained tokens | Met | EdDSA only, alg checked before key lookup. `exp`, `iat`, `sub`, `iss` and `aud` required, with 30 s leeway. 15-minute tokens, monthly key rotation, rate-limited JWKS refetch on an unknown `kid`. Guest tokens: HS256 with their own audience; only a hash of the id is stored |
| V10 OAuth and OIDC | Met | State and PKCE. The login comes from the provider's profile and can't be changed after sign-up |
| V11 Cryptography | Met | `hmac.compare_digest` everywhere; randomness from `secrets`; email pause tokens are domain-separated. Replay window accepted (F7) |
| V12 Secure communication | Met in `prod-local`; plain HTTP in dev | Caddy serves HTTPS with HSTS (`docs/runbooks/prod-local.md`). Service-to-service traffic stays on the internal container network |
| V13 Configuration | Met | Secrets only in `.env` (git-ignored, never built into an image, `.dockerignore`). The API refuses to start in prod without its signing secrets. gitleaks, pip-audit and pnpm audit run in CI; images are scanned (Trivy) |
| V14 Data protection | Met | Export rate-limited and `no-store`; erasure before the sign-in is deleted; retention enforced (ADR 022) |
| V15 Secure coding and architecture | Met | Sandboxes are locked down (ADR 020). The Docker socket goes only to the worker and gateway, never into a sandbox |
| V16 Logging and errors | Met | problem+json with no internals. Request ids are validated and bound to every log line. No secrets or personal data in logs (checked by grep). Sandbox internals stay in the log (F8) |
| V17 WebRTC | Not applicable | |
| AI / prompt injection (beyond ASVS) | Met | Every player or sandbox text reaching a model is fenced as untrusted data, under a data policy (F5) |

## Gateway abuse checklist

| Check | Result |
|---|---|
| Ticket replay | Held: single-use (`GETDEL`), 32 random bytes, 60 s |
| A ticket for another attempt or kind | Held: bound to attempt and kind; ownership is checked when it is issued |
| Foreign origin | Held: refused. No origin (a non-browser client) still needs a ticket |
| Huge frames | Held: refused at 64 KB before buffering (F2) |
| Many sockets | Held: 2 terminals and 3 telemetry per attempt (F2) |
| Input flood, resize flood | Held: throttled (F2) |
| Idle or overlong sessions | Held: per-plan time limit and idle timeout; keystrokes count as activity at most every 20 s |
| The control relay, as root in the sandbox | Held: only the CLI's verbs, for its own attempt; services allow-listed; concurrency capped (F4) |

## Also noted (not findings)

- **The email pause token is in the link's query string,** so it can land in access logs. It only pauses emails and expires. It stays as it is.
- **Idempotency keys are matched with the Authorization header,** and the web mints a fresh token per request, so a retry more than a second apart doesn't match. That's correctness, not security; owed to the API backlog.
