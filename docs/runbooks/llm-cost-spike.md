# LLM cost spike

**Dashboard:** "DevGrill: platform health", *AI spend today*: orange at $3, red at the $5 daily budget (`LLM_DAILY_BUDGET_USD`). *AI calls by feature* says where it went.

**What happens at the cap:** the API refuses further model calls for the rest of the IST day, and features degrade as in an outage (llm-outage.md). Nothing breaks and nothing bills past it: the cap is the guarantee (ADR 013, ADR 016). This runbook is about finding why, before the cap does it every day.

## First five minutes

1. **Which feature, which model, how many calls?**
   ```sql
   SELECT feature, model, count(*) AS calls, round(sum(cost_usd)::numeric, 3) AS usd,
          round(avg(input_tokens)) AS avg_in, round(avg(output_tokens)) AS avg_out
   FROM app.llm_calls WHERE created_at > now() - interval '24 hours'
   GROUP BY 1, 2 ORDER BY usd DESC;
   ```
2. **One player, or everyone?**
   ```sql
   SELECT user_id, count(*), round(sum(cost_usd)::numeric, 3) AS usd
   FROM app.llm_calls WHERE created_at > now() - interval '24 hours'
   GROUP BY 1 ORDER BY usd DESC LIMIT 10;
   ```

## Causes and fixes

| What you find | Fix |
|---|---|
| One player, many calls | Probably a script, or a bug looping a feature. Each plan caps AI teammate messages per day and write-up reviews per period (`domain/entitlements.py`). Look at that player's attempts in the admin console. There is no suspend button yet: if it's abuse, delete the account (Settings, as them) or turn the feature off below |
| One feature's tokens per call jumped | A prompt change, or a context that grew (a long trail or diff). Compare `prompt_version` before and after; prompts are versioned in `devgrill/ai/prompts`. Roll back or trim the input |
| A model's price changed | Check `devgrill/ai/pricing.py` against the provider's price page; update and redeploy |
| Real growth (more players) | Good news. Raise `LLM_DAILY_BUDGET_USD` deliberately, or move a feature to a cheaper model |

## Right now, if you need to stop spending

Turn features off in `.env` (`AI_PERSONAS`, `AI_NUDGES`, `AI_COACH`, `AI_GRADING`, `AI_CLASSIFY` = `false`) and restart the API and worker. Each falls back as in an outage.
