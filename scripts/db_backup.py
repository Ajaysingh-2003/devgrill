"""Postgres backups and the restore drill (Phase 8; docs/runbooks/backup-restore.md).

  uv run python scripts/db_backup.py backup     dump the devgrill database to backups/
  uv run python scripts/db_backup.py drill      back up, restore into a brand-new container,
                                                check every table's rows, time it, clean up
  uv run python scripts/db_backup.py restore F  restore dump F into a brand-new container and
                                                leave it running (to inspect or copy from)

A backup is `pg_dump --format=custom` of the whole `devgrill` database (the app schema and
Better Auth's `auth` schema), with a .json beside it: its SHA-256, the Postgres version, the
migration it is at and the exact row count of every table. Backups older than the newest
KEEP are deleted. Uses the docker CLI; the platform stack must be up (`just deps-up`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKUPS = ROOT / "backups"
EVIDENCE = ROOT / "docs/qc/evidence/phase-8-restore-drill.json"
SOURCE = "devgrill-dev-postgres-1"
IMAGE = "pgvector/pgvector:0.8.7-pg18-trixie"  # the platform's own (infra/compose)
DB, USER = "devgrill", "devgrill"
DRILL = "devgrill-restore-drill"
KEEP = 14
GATE_S = 30 * 60

COUNTS_SQL = """
SELECT n.nspname || '.' || c.relname, 0
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ('app', 'auth') AND c.relkind IN ('r', 'p') AND NOT c.relispartition
ORDER BY 1
"""


def docker(*args: str, stdin: bytes | None = None, check: bool = True) -> bytes:
    result = subprocess.run(  # noqa: S603
        ["docker", *args],  # noqa: S607 (the docker CLI on PATH, as the platform scripts use it)
        input=stdin,
        capture_output=True,
        check=False,
    )
    if check and result.returncode != 0:
        sys.exit(f"docker {' '.join(args[:3])}... failed: {result.stderr.decode()[-2000:]}")
    return result.stdout


def psql(container: str, sql: str) -> list[list[str]]:
    out = docker("exec", container, "psql", "-U", USER, "-d", DB, "-AtF", "\t", "-c", sql)
    return [line.split("\t") for line in out.decode().splitlines() if line]


def counts(container: str) -> dict[str, int]:
    """Exact rows per table (a partitioned table counts all its partitions)."""
    tables = [row[0] for row in psql(container, COUNTS_SQL)]
    if not tables:
        return {}
    # Table names come from the catalog (COUNTS_SQL), not from input.
    union = " UNION ALL ".join(
        f"SELECT '{t}', count(*) FROM {t.split('.')[0]}.\"{t.split('.')[1]}\""  # noqa: S608
        for t in tables
    )
    return {name: int(n) for name, n in psql(container, union)}


def facts(container: str) -> dict[str, Any]:
    version = psql(container, "SHOW server_version")[0][0]
    migration = psql(container, "SELECT version_num FROM public.alembic_version")
    return {
        "postgres": version,
        "migration": migration[0][0] if migration else None,
        "rows": counts(container),
    }


def backup() -> tuple[Path, dict[str, Any]]:
    BACKUPS.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = BACKUPS / f"devgrill-{stamp}.dump"
    started = time.monotonic()
    # The counts are taken in the same moment as the dump; nothing writes during a drill.
    before = facts(SOURCE)
    data = docker("exec", SOURCE, "pg_dump", "-U", USER, "-d", DB, "--format=custom", "-Z", "6")
    path.write_bytes(data)
    meta = {
        "file": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "taken_at": datetime.now(UTC).isoformat(),
        "seconds": round(time.monotonic() - started, 1),
        **before,
    }
    path.with_suffix(".json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    for old in sorted(BACKUPS.glob("devgrill-*.dump"))[:-KEEP]:
        old.unlink()
        old.with_suffix(".json").unlink(missing_ok=True)
    print(f"backup: {path.relative_to(ROOT)} ({len(data) / 2**20:.1f} MB, {meta['seconds']} s)")
    return path, meta


def restore(path: Path, name: str = DRILL) -> dict[str, Any]:
    """A brand-new Postgres container from the platform's image, with the dump restored."""
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != meta["sha256"]:
        sys.exit(f"{path.name}: checksum doesn't match its .json; not restoring")
    timings: dict[str, float] = {}
    t = time.monotonic()
    docker("rm", "-f", name, check=False)
    docker(
        "run", "-d", "--name", name,
        "-e", f"POSTGRES_USER={USER}", "-e", f"POSTGRES_PASSWORD={USER}", "-e", f"POSTGRES_DB={DB}",
        IMAGE, "postgres", "-c", "shared_preload_libraries=pg_stat_statements",
    )  # fmt: skip
    for _ in range(120):
        # The image starts Postgres once to initialise, then for real: wait for the second.
        if b"PostgreSQL init process complete" in _logs(name) and _isready(name):
            break
        time.sleep(1)
    else:
        sys.exit("the new container never became ready")
    timings["container_s"] = round(time.monotonic() - t, 1)
    t = time.monotonic()
    docker("exec", "-i", name, "sh", "-c", "cat > /tmp/restore.dump", stdin=data)
    docker(
        "exec", name, "pg_restore", "-U", USER, "-d", DB, "--exit-on-error", "--no-owner",
        "--jobs", "4", "/tmp/restore.dump",  # noqa: S108 (inside the throwaway container)
    )  # fmt: skip
    timings["restore_s"] = round(time.monotonic() - t, 1)
    t = time.monotonic()
    after = facts(name)
    timings["verify_s"] = round(time.monotonic() - t, 1)
    differ = {
        table: {"backup": n, "restored": after["rows"].get(table)}
        for table, n in meta["rows"].items()
        if after["rows"].get(table) != n
    }
    return {
        "backup": meta["file"],
        "backup_mb": round(meta["bytes"] / 2**20, 2),
        "tables": len(meta["rows"]),
        "rows": sum(meta["rows"].values()),
        "migration": {"backup": meta["migration"], "restored": after["migration"]},
        "postgres": after["postgres"],
        "mismatched_tables": differ,
        **timings,
    }


def _logs(name: str) -> bytes:
    """The container's output, both streams (the entrypoint writes stdout, Postgres stderr)."""
    result = subprocess.run(["docker", "logs", name], capture_output=True, check=False)  # noqa: S603, S607
    return result.stdout + result.stderr


def _isready(name: str) -> bool:
    argv = ["docker", "exec", name, "pg_isready", "-U", USER, "-d", DB, "-h", "127.0.0.1"]
    return subprocess.run(argv, capture_output=True, check=False).returncode == 0  # noqa: S603


def drill() -> int:
    started = time.monotonic()
    path, meta = backup()
    result = restore(path)
    docker("rm", "-f", DRILL, check=False)
    total = round(time.monotonic() - started, 1)
    result |= {
        "backup_s": meta["seconds"],
        "total_s": total,
        "gate_s": GATE_S,
        "ok": not result["mismatched_tables"]
        and result["migration"]["backup"] == result["migration"]["restored"]
        and total < GATE_S,
        "at": datetime.now(UTC).isoformat(),
    }
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["backup", "drill", "restore"])
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    if args.command == "backup":
        backup()
        return 0
    if args.command == "drill":
        return drill()
    if args.file is None:
        parser.error("restore needs a dump file")
    print(json.dumps(restore(args.file, f"{DRILL}-manual"), indent=1))
    print(f"left running as {DRILL}-manual: docker exec -it {DRILL}-manual psql -U {USER} {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
