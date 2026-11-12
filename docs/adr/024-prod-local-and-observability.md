# 024. A production-shaped local stack, and SLIs from Postgres

- Status: accepted (2026-11-11)
- Deciders: owner
- Related: ADR 009 (Windows dev), ADR 020 (sandboxes), ADR 023 (CSP), PLAN Phase 8 (tasks 2 and 3), Track H

## Context

Phase 8 asks for two things:

- **Deployable artefacts, proved:** the app as built images behind HTTPS, passing the full e2e suite. Moving to a server should then be a deployment job.
- **Dashboards and runbooks:** for start and verify success, Temporal backlog, database saturation, LLM outages and LLM cost.

## Decision

### Images and the stack

- **Two images, both built from the repo root, with no secrets in either** (`.dockerignore`; `.env` is read by compose at run time). CI builds them and fails on fixable critical or high vulnerabilities (Trivy, pinned to a commit).
  - **`devgrill/platform`** runs the API, the worker, the gateway and the migrate/seed job, each with its own command. It is one uv workspace, so one image.
  - **`devgrill/web`** is the Next.js standalone server. It is built in the image (`NEXT_OUTPUT=standalone`); a `tools` stage runs Better Auth's migration.
- **`infra/compose/docker-compose.prod-local.yml`:**
  - its own Postgres, Valkey, Temporal and object store;
  - Caddy (its local CA) on https://devgrill.localhost and wss://gateway.devgrill.localhost;
  - one-shot migrations before the app starts;
  - a healthcheck on every service the next one needs.
  - It runs beside the dev stack, with its own volumes and ports.
- **Docker socket:** the worker and gateway get it, because they create and exec into sandboxes. They are the platform's own containers; a sandbox never gets it (ADR 020).
- **Drill images are built at deploy time, on the host:** `prod-up` runs `devgrill-content build` before the stack starts. In production the worker only checks each image exists and matches its content (`SANDBOX_BUILD_IMAGES=false`) and carries no build tools. A runtime build would need the Docker CLI and buildx in the image, and buildx carried known vulnerabilities with no fixed release. In dev the worker still builds what's missing.
- **Behind a proxy, a request's URL is the server's bind address,** not the site's. Redirects and the proxy's Origin check use the configured public origin (`BETTER_AUTH_URL`) instead, and the API trusts `X-Forwarded-For` only from its configured peers.
- **Behind a TLS-intercepting proxy** (this office network), the web build takes the proxy's CA as a build secret, never kept in a layer.

### Tested: the full e2e suite against the stack

`just prod-e2e`:

1. switches the stack to an e2e database and the mock GitHub (an override file);
2. runs the whole suite;
3. switches the stack back.

The browser reaches the mock GitHub on localhost, and the web container reaches it on `host.docker.internal` (`GITHUB_OAUTH_SERVER_URL`).

### Observability: Grafana's OTel image, and SLIs read from Postgres

- **`grafana/otel-lgtm`** gives Grafana, Prometheus, Tempo and Loki behind one OTLP endpoint, in one container. The API sends its traces there (`OTEL_ENABLED`).
- **The SLIs are queries on the platform's own tables,** not new metrics. Postgres records every attempt, state change, verify run and model call:
  - attempt start success;
  - verify success;
  - time to active;
  - start failures with their reasons;
  - work stuck in provisioning or verify (the Temporal backlog's symptom);
  - connections and locks;
  - AI failures and spend.

  The numbers then match what players saw, and nothing is instrumented twice.
- **The dashboards** are generated from `scripts/grafana_dashboards.py` (the queries live there) and provisioned read-only. Each panel links to its runbook in `docs/runbooks/`.

## Consequences

- **Positive:**
  - One command brings up what a server would run, and the e2e suite proves it.
  - The dashboards need no new code paths in the app.
- **Negative:**
  - **The SLIs refresh when Grafana queries,** not in real time, and alerting is not wired up: on this machine, a person watching is the alert.
  - **Grafana reads Postgres as the app's own user.** That's acceptable locally; a server should give it a read-only role.
  - **The Temporal backlog is seen by its symptom** (stuck attempts), not from Temporal's task-queue metrics. The runbook shows how to read those directly.
- **Track H:**
  - a read-only database role for dashboards;
  - alerts (Grafana alerting or the host's);
  - real certificates;
  - Temporal's own metrics scraped.
