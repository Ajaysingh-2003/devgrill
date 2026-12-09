"""The admin panel saves a setting (fault data): free delivery from "499.00", in rupees and as
text, where the storefront expects whole cents. The panel writes Postgres, then the cache, so
the change shows at once. Runs in the tools container."""

import json
import subprocess

import redis

VALUE = {"free_over_cents": "499.00", "fee_cents": 4900, "express_cents": 9900}
SQL = "UPDATE site_config SET value = :'value'::jsonb, updated_at = now() WHERE name = 'delivery';"

# The value goes in as a psql variable (:'value'), never spliced into the SQL. Fixed arguments,
# and psql is on the tools image's PATH.
subprocess.run(  # noqa: S603
    ["psql", "-v", "ON_ERROR_STOP=1", "-v", f"value={json.dumps(VALUE)}"],  # noqa: S607
    input=SQL,
    text=True,
    check=True,
)
redis.Redis(host="redis-db", port=6379, socket_timeout=10).set(
    "config:delivery", json.dumps(VALUE), ex=300
)
