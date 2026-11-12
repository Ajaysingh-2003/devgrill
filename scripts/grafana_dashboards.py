"""Write the platform dashboards (infra/observability/grafana/dashboards/*.json).

  uv run python scripts/grafana_dashboards.py

The SLIs come straight from Postgres, which records every attempt, verify run and model call:
nothing to instrument twice, and the numbers match what players saw. Each panel names the
runbook to open when it goes red (docs/runbooks/). Edit the queries here, not in the JSON.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "infra/observability/grafana/dashboards"
DS = {"type": "grafana-postgresql-datasource", "uid": "devgrill-pg"}
RUNBOOKS = "https://github.com/Ajaysingh-2003/devgrill/blob/main/docs/runbooks"

# ------------------------------------------------------------------------------- SLIs

#: Attempts that got a sandbox, out of those that either got one or failed trying. Abandoned
#: before it was ready, or still provisioning, counts neither way.
START_SUCCESS = """
WITH started AS (
  SELECT a.state,
         EXISTS (SELECT 1 FROM app.attempt_events e
                 WHERE e.attempt_id = a.id AND e.type = 'state'
                   AND e.payload->>'to' = 'active') AS reached
  FROM app.attempts a
  WHERE $__timeFilter(a.started_at)
)
SELECT 100.0 * count(*) FILTER (WHERE reached)
       / NULLIF(count(*) FILTER (WHERE reached OR state = 'failed'), 0) AS "start success %"
FROM started
"""

#: Verify runs that came to a verdict (passed, partial or failed), out of all that finished.
VERIFY_SUCCESS = """
SELECT 100.0 * count(*) FILTER (WHERE status IN ('passed', 'partial', 'failed'))
       / NULLIF(count(*) FILTER (WHERE status IN ('passed', 'partial', 'failed', 'error')), 0)
       AS "verify success %"
FROM app.verify_runs
WHERE $__timeFilter(started_at)
"""

TIME_TO_ACTIVE = """
SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY s) AS "p50 s",
       percentile_cont(0.95) WITHIN GROUP (ORDER BY s) AS "p95 s"
FROM (
  SELECT EXTRACT(EPOCH FROM (min(e.ts) - a.started_at)) AS s
  FROM app.attempts a JOIN app.attempt_events e
    ON e.attempt_id = a.id AND e.type = 'state' AND e.payload->>'to' = 'active'
  WHERE $__timeFilter(a.started_at)
  GROUP BY a.id, a.started_at
) t
"""

STARTS_OVER_TIME = """
SELECT $__timeGroupAlias(a.started_at, '1h'),
       count(*) FILTER (WHERE a.state <> 'failed') AS "started",
       count(*) FILTER (WHERE a.state = 'failed') AS "failed"
FROM app.attempts a
WHERE $__timeFilter(a.started_at)
GROUP BY 1 ORDER BY 1
"""

START_FAILURES = """
SELECT a.started_at AS "when", sc.slug AS drill,
       COALESCE(e.payload->>'reason', '') AS reason
FROM app.attempts a
JOIN app.scenario_versions sv ON sv.id = a.scenario_version_id
JOIN app.scenarios sc ON sc.id = sv.scenario_id
LEFT JOIN LATERAL (
  SELECT payload FROM app.attempt_events
  WHERE attempt_id = a.id AND type = 'state' AND payload->>'to' = 'failed'
  ORDER BY id DESC LIMIT 1
) e ON true
WHERE a.state = 'failed' AND $__timeFilter(a.started_at)
ORDER BY a.started_at DESC LIMIT 50
"""

# ---------------------------------------------------------------------------- health

STUCK_PROVISIONING = """
SELECT count(*) AS "provisioning > 3 min"
FROM app.attempts WHERE state = 'provisioning' AND started_at < now() - interval '3 minutes'
"""

STUCK_VERIFY = """
SELECT count(*) AS "verify running > 15 min"
FROM app.verify_runs
WHERE status IN ('queued', 'running') AND started_at < now() - interval '15 minutes'
"""

LIVE_SANDBOXES = """
SELECT count(*) AS "live sandboxes"
FROM app.sandbox_sessions WHERE state IN ('provisioning', 'active')
"""

DB_CONNECTIONS = """
SELECT count(*) AS "connections",
       current_setting('max_connections')::int AS "max",
       count(*) FILTER (WHERE state = 'active') AS "running",
       count(*) FILTER (WHERE wait_event_type = 'Lock') AS "waiting on locks",
       COALESCE(max(EXTRACT(EPOCH FROM now() - query_start)) FILTER (WHERE state = 'active'), 0)
         AS "longest query s"
FROM pg_stat_activity WHERE datname = current_database()
"""

DB_SIZE = """
SELECT pg_size_pretty(pg_database_size(current_database())) AS "database size",
       (SELECT round(100.0 * sum(blks_hit) / NULLIF(sum(blks_hit) + sum(blks_read), 0), 2)
        FROM pg_stat_database WHERE datname = current_database()) AS "cache hit %",
       (SELECT deadlocks FROM pg_stat_database WHERE datname = current_database()) AS "deadlocks"
"""

LLM_ERRORS = """
SELECT $__timeGroupAlias(created_at, '10m'),
       count(*) FILTER (WHERE status = 'ok') AS "ok",
       count(*) FILTER (WHERE status <> 'ok') AS "failed"
FROM app.llm_calls WHERE $__timeFilter(created_at)
GROUP BY 1 ORDER BY 1
"""

LLM_SPEND_TODAY = """
SELECT COALESCE(sum(cost_usd), 0)::float AS "spent today (USD)"
FROM app.llm_calls
WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'
"""

LLM_SPEND_BY_FEATURE = """
SELECT feature, count(*) AS calls, round(sum(cost_usd)::numeric, 4) AS "USD",
       round(100.0 * count(*) FILTER (WHERE status <> 'ok') / count(*), 1) AS "failed %"
FROM app.llm_calls WHERE $__timeFilter(created_at)
GROUP BY feature ORDER BY 3 DESC
"""


# ---------------------------------------------------------------------------- panels


def target(sql: str, fmt: str = "table") -> dict[str, Any]:
    return {
        "datasource": DS,
        "rawQuery": True,
        "editorMode": "code",
        "format": fmt,
        "rawSql": sql.strip(),
        "refId": "A",
    }


def stat(
    title: str,
    sql: str,
    x: int,
    y: int,
    *,
    unit: str = "none",
    steps: list[tuple[str, float | None]],
    runbook: str,
    w: int = 6,
    h: int = 5,
) -> dict[str, Any]:
    return {
        "type": "stat",
        "title": title,
        "description": f"Red? {RUNBOOKS}/{runbook}",
        "links": [{"title": "Runbook", "url": f"{RUNBOOKS}/{runbook}"}],
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(sql)],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "decimals": 1,
                "thresholds": {
                    "mode": "absolute",
                    "steps": [{"color": c, "value": v} for c, v in steps],
                },
            },
            "overrides": [],
        },
        "options": {
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "colorMode": "background",
            "textMode": "value_and_name",
        },
    }


def series(
    title: str, sql: str, x: int, y: int, *, runbook: str, w: int = 12, h: int = 8
) -> dict[str, Any]:
    return {
        "type": "timeseries",
        "title": title,
        "description": f"{RUNBOOKS}/{runbook}",
        "links": [{"title": "Runbook", "url": f"{RUNBOOKS}/{runbook}"}],
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(sql, "time_series")],
        "fieldConfig": {
            "defaults": {"custom": {"drawStyle": "bars", "stacking": {"mode": "normal"}}},
            "overrides": [],
        },
    }


def table(
    title: str, sql: str, x: int, y: int, *, runbook: str, w: int = 24, h: int = 8
) -> dict[str, Any]:
    return {
        "type": "table",
        "title": title,
        "description": f"{RUNBOOKS}/{runbook}",
        "links": [{"title": "Runbook", "url": f"{RUNBOOKS}/{runbook}"}],
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(sql)],
    }


def dashboard(uid: str, title: str, panels: list[dict[str, Any]], frm: str) -> dict[str, Any]:
    for i, panel in enumerate(panels, 1):
        panel["id"] = i
    return {
        "uid": uid,
        "title": title,
        "tags": ["devgrill"],
        "timezone": "Asia/Kolkata",
        "schemaVersion": 41,
        "refresh": "1m",
        "time": {"from": frm, "to": "now"},
        "panels": panels,
    }


SLO = "sandbox-start-failures.md"
GOOD_99 = [("red", None), ("orange", 95.0), ("green", 99.0)]


def slos() -> dict[str, Any]:
    return dashboard(
        "devgrill-slos",
        "DevGrill: platform SLOs",
        [
            stat(
                "Attempt start success (target 99%)",
                START_SUCCESS,
                0,
                0,
                unit="percent",
                steps=GOOD_99,
                runbook=SLO,
            ),
            stat(
                "Verify success (target 99%)",
                VERIFY_SUCCESS,
                6,
                0,
                unit="percent",
                steps=GOOD_99,
                runbook="sandbox-start-failures.md",
            ),
            stat(
                "Time to active",
                TIME_TO_ACTIVE,
                12,
                0,
                unit="s",
                steps=[("green", None), ("orange", 45.0), ("red", 90.0)],
                runbook=SLO,
                w=12,
            ),
            series("Attempts started and failed", STARTS_OVER_TIME, 0, 5, runbook=SLO, w=24),
            table("Sandbox start failures", START_FAILURES, 0, 13, runbook=SLO),
        ],
        "now-7d",
    )


def health() -> dict[str, Any]:
    return dashboard(
        "devgrill-health",
        "DevGrill: platform health",
        [
            stat(
                "Starts stuck in provisioning",
                STUCK_PROVISIONING,
                0,
                0,
                steps=[("green", None), ("red", 1.0)],
                runbook="temporal-backlog.md",
            ),
            stat(
                "Verify runs stuck",
                STUCK_VERIFY,
                6,
                0,
                steps=[("green", None), ("red", 1.0)],
                runbook="temporal-backlog.md",
            ),
            stat(
                "Live sandboxes",
                LIVE_SANDBOXES,
                12,
                0,
                steps=[("green", None), ("orange", 4.0)],
                runbook="sandbox-start-failures.md",
            ),
            stat(
                "AI spend today, USD (budget 5)",
                LLM_SPEND_TODAY,
                18,
                0,
                unit="currencyUSD",
                steps=[("green", None), ("orange", 3.0), ("red", 5.0)],
                runbook="llm-cost-spike.md",
            ),
            stat(
                "Database connections",
                DB_CONNECTIONS,
                0,
                5,
                steps=[("green", None), ("orange", 60.0), ("red", 85.0)],
                runbook="db-saturation.md",
                w=16,
            ),
            stat(
                "Database", DB_SIZE, 16, 5, steps=[("green", None)], runbook="db-saturation.md", w=8
            ),
            series("AI calls, ok and failed", LLM_ERRORS, 0, 10, runbook="llm-outage.md"),
            table(
                "AI calls by feature",
                LLM_SPEND_BY_FEATURE,
                12,
                10,
                runbook="llm-cost-spike.md",
                w=12,
            ),
        ],
        "now-24h",
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for board in (slos(), health()):
        path = OUT / f"{board['uid']}.json"
        path.write_text(json.dumps(board, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
