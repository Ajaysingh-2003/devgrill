# LLM outage: AI features failing

**Dashboard:** "DevGrill: platform health":

- *AI calls, ok and failed* shows failed calls climbing;
- *AI calls by feature* shows a feature's "failed %" high.

**What players see:** less than you'd fear, because every AI feature degrades on its own (ADR 016):

- teammates fall back to their written lines;
- nudges stop;
- postmortem grading and the coach say "unavailable right now" and keep the work;
- case-file reviews say "unavailable", and the answers are saved.

Drills, verify and scoring never depend on a model.

## First five minutes

1. **Is it them or us?**
   - Check https://status.openai.com.
   - Then the API's logs:
     ```powershell
     docker compose -f infra/compose/docker-compose.prod-local.yml logs --since 15m api worker | Select-String "llm|openai|AiUnavailable"
     ```
2. **The error, by feature:** the `llm_calls` table has `status` per call:
   ```sql
   SELECT feature, status, count(*) FROM app.llm_calls
   WHERE created_at > now() - interval '30 minutes' GROUP BY 1, 2 ORDER BY 1, 2;
   ```

## Causes and fixes

| What you find | Fix |
|---|---|
| The provider is down or rate-limiting | Wait: the fallback model (`LLM_MODEL_FALLBACK`) is tried after retries, and features degrade. Nothing to do unless it lasts. Then turn the noisiest features off (`AI_PERSONAS=false`, `AI_NUDGES=false`) and restart the API and worker |
| `401` or `invalid_api_key` | The key in `.env` was rotated or revoked. Put the new one in `.env` (never commit it) and restart the API and worker |
| Every call `budget` | The daily cap (`LLM_DAILY_BUDGET_USD`) is reached: that's llm-cost-spike.md, not an outage |
| Timeouts only | The provider is slow. `LLM_TIMEOUT_S` (45 s) bounds every call. If they're consistent, move fast features to a faster model (`LLM_MODEL_FAST`) |

## Afterwards

Grades that failed during the outage can be asked for again by the player (the postmortem is kept). Nothing needs replaying.
