# 023. A strict, nonce-based Content-Security-Policy

- Status: accepted (2026-11-11)
- Deciders: owner
- Related: ADR 010 (web app), PLAN Phase 8 (task 4, gate: "CSP has no `unsafe-inline` scripts")

## Context

A Content-Security-Policy is the backstop for cross-site scripting. If markup we didn't intend gets into a page (a player's handle, a write-up, a scenario's text), the browser still refuses to run script that the page didn't vouch for. Phase 8 asks for one that is strict and nonce-based: no `'unsafe-inline'` scripts.

The app used Cache Components with partial prerendering. Every page had a static HTML shell, built ahead of time and served to everyone. Next.js puts the request's nonce on the scripts it renders per request, but a shell built ahead of time has no request and so no nonce. We measured it on a production build:

- **`/privacy`:** 18 inline scripts, none with a nonce.
- **`/sign-in`:** 5 of 8 had one.

Under a nonce policy the browser blocked the rest, and pages stopped working. Next's own guide says the same: partial prerendering and nonces don't mix.

## Decision

### Every page renders per request

The root layout awaits `connection()` and exports `instant = false`: a blocking route, with no prerendered shell. Next.js reads the nonce from the request's CSP header and puts it on every script it renders. Cache Components stays on, so its navigation behaviour (Activity) is unchanged.

### The policy (`apps/web/lib/csp.ts`, set in `proxy.ts`)

- **`script-src 'self' 'nonce-<per request>' 'sha256-<theme script>' 'strict-dynamic'`:**
  - no `'unsafe-inline'`;
  - `'unsafe-eval'` only in development, where React needs it.
  - The theme script, which runs before paint, is allowed by its hash, computed from the same source the layout inlines.
- **`style-src 'self' 'unsafe-inline'`:** React and Motion set style attributes, and a style can't run script.
- **`img-src`:** self, blob and data URLs, and GitHub avatars.
- **`connect-src`:** self, and the gateway's WebSocket origin.
- **The rest:** `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`, and `upgrade-insecure-requests` on HTTPS.

### Other headers

- `X-Content-Type-Options: nosniff`;
- `Referrer-Policy: strict-origin-when-cross-origin`;
- `X-Frame-Options: DENY`;
- `Cross-Origin-Opener-Policy: same-origin`;
- a `Permissions-Policy` that turns off camera, microphone, location, payment and USB;
- HSTS on HTTPS.

### Tested

`e2e/csp.spec.ts` checks that public, signed-in and workspace pages:

- send the policy;
- load with no violation;
- hydrate.

It also checks that injected markup with an inline handler (what an XSS would add) doesn't run.

## Consequences

- **Positive:**
  - Script injection is blocked by the browser, whatever slips past escaping.
  - The policy is one file, and it is tested.
- **Negative:**
  - **No static shells:** a page's first byte waits for its server render, and a CDN can't cache pages (it couldn't with a per-request nonce anyway).
  - **Speed:** here, on this machine, that is tens of milliseconds, and the e2e suite's timings didn't move. Hosting (Track H) should measure TTFB before launch.
  - **A third-party script** has to be loaded by a nonced script ('strict-dynamic') or added to the policy.
- **Alternatives considered:**
  - **Turning Cache Components off** (`force-dynamic`): same effect, but it changes navigation (no Activity) for no gain.
  - **Per-route script hashes, computed after the build:** brittle (dynamic routes, streamed scripts) and a long header.
  - **Next's experimental SRI:** it hashes script files, not the inline scripts every page has.
  - **`'unsafe-inline'`:** fails the gate, and turns the policy into decoration.
