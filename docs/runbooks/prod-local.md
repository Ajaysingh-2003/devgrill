# The production-shaped local stack

DevGrill as it would run on a server: built images, no dev servers, HTTPS in front, on this machine (PLAN Phase 8).

| Address | What |
|---|---|
| https://devgrill.localhost | the web app (Caddy → web; the web server reaches the API inside the stack) |
| wss://gateway.devgrill.localhost | terminal and telemetry WebSockets |
| http://localhost:3300 | Grafana: the platform SLO and health dashboards, and traces |
| http://localhost:18233 | Temporal UI |
| http://localhost:18025 | Mailpit (the daily email) |
| `127.0.0.1:55432` | its Postgres (backups, the restore drill, e2e checks) |

It has its own data (`devgrill-prod_*` volumes) and runs beside the dev stack (`just deps-up`, `just dev`).

## Start and stop

```powershell
just prod-up     # builds the images, migrates (app + auth), seeds, starts; waits until healthy
just prod-down   # stops; data is kept
```

What starts (infra/compose/docker-compose.prod-local.yml):

- **The app:**
  - `api`, `worker` and `gateway` (one image, `infra/docker/platform.Dockerfile`);
  - `web` (`infra/docker/web.Dockerfile`, the Next.js standalone server);
  - `caddy`.
- **Data and services:** Postgres, Valkey, Temporal, the object store, Mailpit and `observability` (Grafana's all-in-one OTel image).
- **One-shot jobs, run before the app starts:** `migrate` and `auth-migrate`.

Secrets come from the repo's `.env` at run time and are never built into an image. On a network that re-signs TLS, the web build needs the proxy's CA (infra/docker/README.md).

## Trust Caddy's certificate (once)

Caddy issues `devgrill.localhost` from its own local CA. Until Windows trusts that CA, the browser warns.

```powershell
docker compose -f infra/compose/docker-compose.prod-local.yml cp caddy:/data/caddy/pki/authorities/local/root.crt caddy-root.crt
Import-Certificate -FilePath caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root
Remove-Item caddy-root.crt
```

Windows asks you to confirm. The CA lives in the `caddy-data` volume, so this is needed again only if that volume is deleted.

## Sign in with GitHub

The dev OAuth App's callback is `http://localhost:3000/...`, and GitHub allows one callback per app. Register a second OAuth App (docs/runbooks/github-oauth.md) with:

- homepage `https://devgrill.localhost`;
- callback `https://devgrill.localhost/api/auth/callback/github`.

Then add to `.env`:

```dotenv
PROD_GITHUB_CLIENT_ID=<its client id>
PROD_GITHUB_CLIENT_SECRET=<its client secret>
```

Run `just prod-up` again.

## Test it

```powershell
just prod-e2e
```

This runs the full browser e2e suite against this stack:

1. it switches the stack to its own `devgrill_e2e` database and the mock GitHub (docker-compose.prod-local.e2e.yml);
2. runs the suite;
3. switches the stack back.

The suite's arguments pass through, for example `just prod-e2e e2e/csp.spec.ts`.

## When something is wrong

| Symptom | Look at |
|---|---|
| `prod-up` stops at `migrate` | `docker logs devgrill-prod-migrate-1` (a migration, or a drill failing validation during the seed) |
| The site doesn't answer | `docker compose -f infra/compose/docker-compose.prod-local.yml ps`, then that service's logs |
| A red panel in Grafana | The panel links to its runbook (sandbox-start-failures, temporal-backlog, db-saturation, llm-outage, llm-cost-spike) |
| Data to keep before an experiment | This stack's database: `docker exec devgrill-prod-postgres-1 pg_dump -U devgrill -Fc -f /tmp/prod.dump devgrill`, then `docker cp devgrill-prod-postgres-1:/tmp/prod.dump backups/prod-local.dump`. Don't use PowerShell's `>`, which re-encodes binary output. Restoring: docs/runbooks/backup-restore.md |
