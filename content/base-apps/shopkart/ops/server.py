"""The company's shared services, as a ShopKart job sees them from the outside.

Off-site storage (think object storage):
  PUT    /backups/<name>        store a file (the newest 12 are kept)
  GET    /backups               what is stored, newest first: name, bytes, at
  GET    /backups/<name>        the file
Restore test: loads a stored .sql.gz into an empty Postgres and counts what came back
  POST   /restore-test/<name>   -> {"ok", "tables", "newest_order_id", "errors"}
Mail relay: refuses mail it can't authenticate (DMARC), like any modern one
  POST   /mail {"from", "to", "subject", "body"}
Pager: wakes the engineer on call
  POST   /pages {"service", "summary"}
  GET    /pages                 the pages so far, newest first

Port 8081 is the sandbox's control panel for probes, not part of the services:
  POST /_config {"refuse_uploads_s"}
"""

from __future__ import annotations

import gzip
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

STORE = Path(os.environ.get("STORE", "/srv/store"))
SCRATCH = os.environ.get("SCRATCH", "/srv/scratch")
KEEP = 12
MAX_BYTES = 64 * 1024 * 1024
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
NIGHTS = 7
#: A restore that loses one of these is a failed restore; the rest (extensions, comments,
#: ownership a plain role can't set) is noise.
ESSENTIAL = ("CREATE TABLE", "COPY", "ALTER TABLE ONLY", "CREATE INDEX", "CREATE UNIQUE INDEX")

lock = threading.Lock()
restore_lock = threading.Lock()
pages: list[dict[str, Any]] = []
refuse_until = 0.0


def log(level: str, msg: str, **fields: Any) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    entry = {"ts": f"{stamp}.000Z", "level": level, "service": "ops-gateway", "msg": msg}
    print(json.dumps({**entry, **fields}, separators=(",", ":")), flush=True)


# ------------------------------------------------------------------------------ storage


def seed_nights() -> None:
    """What the nightly backups have left so far: one file a night, every one of them empty."""
    STORE.mkdir(parents=True, exist_ok=True)
    if any(STORE.iterdir()):
        return
    empty = gzip.compress(b"", mtime=0)
    for night in range(NIGHTS, 0, -1):
        at = time.time() - night * 86_400
        path = STORE / time.strftime("shopkart-%Y%m%d-010000.sql.gz", time.gmtime(at))
        path.write_bytes(empty)
        os.utime(path, (at, at))


def stored() -> list[dict[str, Any]]:
    files = [(p, p.stat()) for p in STORE.iterdir() if not p.name.startswith(".")]
    files.sort(key=lambda f: f[1].st_mtime, reverse=True)
    return [{"name": p.name, "bytes": s.st_size, "at": round(s.st_mtime, 3)} for p, s in files]


def prune() -> None:
    for old in stored()[KEEP:]:
        (STORE / old["name"]).unlink(missing_ok=True)


# ------------------------------------------------------------------------------ restore test


def statements(lines: Iterator[str]) -> Iterator[tuple[str, Iterator[str] | None]]:
    """(statement, rows) of a plain pg_dump file: rows for a COPY, None for anything else.
    psql's own commands (backslash lines) are skipped, never run."""

    def rows() -> Iterator[str]:
        for line in lines:
            if line.rstrip("\n") == "\\.":
                return
            yield line

    pending: list[str] = []
    for line in lines:
        if not pending and (not line.strip() or line.startswith(("--", "\\"))):
            continue
        pending.append(line)
        if not line.rstrip().endswith(";"):
            continue
        statement = "".join(pending).strip()
        pending = []
        if statement.startswith("COPY ") and statement.endswith("FROM stdin;"):
            block = rows()
            yield statement, block
            for _ in block:  # whatever the restore didn't read
                pass
        else:
            yield statement, None


def restore(path: Path) -> dict[str, Any]:
    with psycopg.connect("host=/tmp user=postgres dbname=postgres", autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS restore_test WITH (FORCE)")
        admin.execute("CREATE DATABASE restore_test OWNER shopkart TEMPLATE template0")
    errors: list[str] = []
    failed = False
    with psycopg.connect("host=/tmp user=shopkart dbname=restore_test", autocommit=True) as conn:
        try:
            with gzip.open(path, "rt", encoding="utf-8", newline="\n") as dump:
                for statement, rows in statements(iter(dump)):
                    try:
                        if rows is None:
                            conn.execute(statement.encode())
                        else:
                            with conn.cursor().copy(statement.rstrip(";").encode()) as copy:
                                for row in rows:
                                    copy.write(row)
                    except psycopg.Error as exc:
                        if statement.startswith(ESSENTIAL):
                            failed = True
                            first = str(exc).splitlines()[:1]
                            errors.append(f"{statement[:60]}: {first[0] if first else 'failed'}")
        except (OSError, EOFError, UnicodeDecodeError) as exc:
            failed = True
            errors.append(f"unreadable file: {type(exc).__name__}")
        conn.execute("SET search_path = public")
        names = [
            row[0]
            for row in conn.execute(
                "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'public'"
                " ORDER BY tablename"
            )
        ]
        tables: dict[str, int] = {}
        for name in names:
            count = sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name))
            row = conn.execute(count).fetchone()
            tables[name] = int(row[0]) if row else 0
        newest = None
        if "orders" in tables:
            row = conn.execute("SELECT max(id) FROM public.orders").fetchone()
            newest = row[0] if row else None
    if not tables:
        failed = True
        errors.append("nothing came back: the file holds no tables")
    return {"ok": not failed, "tables": tables, "newest_order_id": newest, "errors": errors[:5]}


# ------------------------------------------------------------------------------ http


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def reply(self, status: int, body: Any) -> None:
        data = body if isinstance(body, bytes) else (json.dumps(body, indent=2) + "\n").encode()
        kind = "application/gzip" if isinstance(body, bytes) else "application/json"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self) -> bytes | None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BYTES:
            self.close_connection = True
            return None
        return self.rfile.read(length)

    def json_body(self) -> dict[str, Any]:
        try:
            data = json.loads(self.body() or b"{}")
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def backup_path(self) -> Path | None:
        name = self.path.split("?")[0].rsplit("/", 1)[-1]
        return STORE / name if NAME.match(name) else None

    def do_GET(self) -> None:
        path = self.path.split("?")[0].rstrip("/")
        if path == "/healthz":
            self.reply(200, {"status": "ok"})
        elif path == "/backups":
            self.reply(200, stored())
        elif path == "/pages":
            with lock:
                self.reply(200, list(reversed(pages)))
        elif path.startswith("/backups/") and (found := self.backup_path()) and found.is_file():
            self.reply(200, found.read_bytes())
        else:
            self.reply(404, {"error": "not found"})

    def do_PUT(self) -> None:
        data = self.body()
        target = self.backup_path()
        if data is None:
            return self.reply(413, {"error": "too large"})
        if not self.path.startswith("/backups/") or target is None:
            return self.reply(404, {"error": "not found"})
        if time.monotonic() < refuse_until:
            log("warning", "upload refused", name=target.name)
            return self.reply(503, {"error": "storage is unavailable"})
        part = STORE / f".{target.name}.part"
        with lock:
            part.write_bytes(data)
            part.replace(target)
            prune()
        log("info", "backup stored", name=target.name, bytes=len(data))
        return self.reply(201, {"name": target.name, "bytes": len(data)})

    def do_POST(self) -> None:
        global refuse_until
        port = self.server.server_address[1]
        path = self.path.split("?")[0].rstrip("/")
        if port == 8081:
            seconds = float(self.json_body().get("refuse_uploads_s") or 0)
            refuse_until = time.monotonic() + seconds
            return self.reply(200, {"refuse_uploads_s": seconds})
        if path == "/mail":
            mail = self.json_body()
            reason = "550 5.7.26 not accepted: unauthenticated mail (DMARC policy reject)"
            log(
                "warning",
                "mail rejected",
                sender=str(mail.get("from", ""))[:80],
                subject=str(mail.get("subject", ""))[:200],
                reason=reason,
            )
            return self.reply(422, {"error": reason})
        if path == "/pages":
            page = self.json_body()
            entry = {
                "at": round(time.time(), 3),
                "service": str(page.get("service", ""))[:80],
                "summary": str(page.get("summary", ""))[:300],
            }
            with lock:
                pages.append(entry)
                del pages[:-200]
            log("warning", "page sent", to=entry["service"], summary=entry["summary"])
            return self.reply(202, entry)
        if path.startswith("/restore-test/"):
            found = self.backup_path()
            if found is None or not found.is_file():
                return self.reply(404, {"error": "no such backup"})
            started = time.monotonic()
            # A snapshot: an upload of the same name must not change it under the restore.
            with restore_lock:
                copy = STORE / ".restoring"
                with lock:
                    copy.write_bytes(found.read_bytes())
                try:
                    result = restore(copy)
                finally:
                    copy.unlink(missing_ok=True)
            seconds = round(time.monotonic() - started, 1)
            log("info", "restore test", name=found.name, ok=result["ok"], seconds=seconds)
            return self.reply(200, {"name": found.name, **result, "seconds": seconds})
        return self.reply(404, {"error": "not found"})


def serve(port: int) -> None:
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # noqa: S104 (a container)
    server.daemon_threads = True
    server.serve_forever()


def main() -> None:
    seed_nights()
    # A restart after a hard stop leaves this behind.
    (Path(SCRATCH) / "postmaster.pid").unlink(missing_ok=True)
    postgres = subprocess.Popen(  # noqa: S603
        ["postgres", "-D", SCRATCH],  # noqa: S607
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    threading.Thread(target=serve, args=(8081,), daemon=True).start()
    threading.Thread(target=serve, args=(8080,), daemon=True).start()
    log("info", "started")
    sys.exit(postgres.wait())


if __name__ == "__main__":
    main()
