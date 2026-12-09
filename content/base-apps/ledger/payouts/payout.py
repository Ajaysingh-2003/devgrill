"""Payout host: pays merchants for their card settlements.

Every host in the payout fleet runs its own copy of this file: the fleet starts one process per
host, and `rollout.py` copies each release to the hosts. A host takes pending settlements in
batches (FOR UPDATE SKIP LOCKED, so two hosts never take the same one) and pays each from the
house's clearing balance to the merchant: a transfer, two entries and both balances, in the
batch's transaction. Settlements are paid in the payout run after capture (PAYOUT_AFTER_S).

Resend: when the bank bounces a merchant's payout file, ops set `payout_flags.fast` for that
merchant, and every pass sends the merchant's recent settlements again until the bank has them.

Logs JSON lines; the fleet passes the host's name in HOST and config/fleet.env in the
environment.
"""

from __future__ import annotations

import json
import logging
import os
import signal
import sys
import time
from typing import Any

import psycopg

RELEASE = "41"
HOST = os.environ.get("HOST", "payout-?")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://ledger:ledger@postgres-db:5432/ledger")
HOUSE_ACCOUNT = 0
BATCH = int(os.environ.get("BATCH", "20"))
POLL_S = float(os.environ.get("POLL_S", "1"))
PAYOUT_AFTER_S = float(os.environ.get("PAYOUT_AFTER_S", "8"))
#: A bounced payout file covers the last ten minutes of settlements.
RESEND_WINDOW_S = 600
RESEND_BATCH = 10


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname.lower(),
            "service": "payouts",
            "host": HOST,
            "release": RELEASE,
            "msg": record.getMessage(),
        }
        entry.update({k[2:]: v for k, v in record.__dict__.items() if k.startswith("x_")})
        return json.dumps(entry, separators=(",", ":"))


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler])
log = logging.getLogger("payout")

running = True


def stop(*_: Any) -> None:
    global running
    running = False


def pay(conn: psycopg.Connection[Any], merchant_id: int, amount: int) -> int:
    """Moves `amount` to the merchant; the house is debited once per batch, by the caller."""
    row = conn.execute(
        "INSERT INTO transfers (from_account, to_account, amount_cents, kind)"
        " VALUES (%s, %s, %s, 'settlement') RETURNING id",
        (HOUSE_ACCOUNT, merchant_id, amount),
    ).fetchone()
    assert row is not None
    transfer_id = row[0]
    conn.execute(
        "INSERT INTO entries (transfer_id, account_id, amount_cents)"
        " VALUES (%s, %s, %s), (%s, %s, %s)",
        (transfer_id, merchant_id, amount, transfer_id, HOUSE_ACCOUNT, -amount),
    )
    conn.execute(
        "UPDATE accounts SET balance_cents = balance_cents + %s, updated_at = now() WHERE id = %s",
        (amount, merchant_id),
    )
    return transfer_id


def debit_house(conn: psycopg.Connection[Any], total: int) -> None:
    conn.execute(
        "UPDATE accounts SET balance_cents = balance_cents - %s, updated_at = now() WHERE id = %s",
        (total, HOUSE_ACCOUNT),
    )


def claim(conn: psycopg.Connection[Any]) -> list[tuple[int, int, int]]:
    """The one place that decides what gets paid: pending settlements due in this run."""
    return conn.execute(
        "SELECT id, merchant_id, amount_cents FROM settlements"
        " WHERE status = 'pending' AND created_at < now() - make_interval(secs => %s)"
        " ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED",
        (PAYOUT_AFTER_S, BATCH),
    ).fetchall()


def settle(conn: psycopg.Connection[Any]) -> int:
    """Pays out one batch in one transaction; returns how many settlements it paid."""
    with conn.transaction():
        batch = claim(conn)
        # Credit merchants in id order, as transfers lock accounts in that order too.
        batch.sort(key=lambda settlement: settlement[1])
        for settlement_id, merchant_id, amount in batch:
            transfer_id = pay(conn, merchant_id, amount)
            conn.execute(
                "UPDATE settlements SET status = 'settled', transfer_id = %s, settled_at = now()"
                " WHERE id = %s",
                (transfer_id, settlement_id),
            )
        if batch:
            debit_house(conn, sum(amount for _, _, amount in batch))
    return len(batch)


def resend(conn: psycopg.Connection[Any]) -> int:
    """Sends fast merchants' recent settlements again, for a payout file the bank bounced.

    Settlements that are already paid are filtered out in claim(): since 2019 that is the one
    place that decides what gets paid.
    """
    with conn.transaction():
        rows = conn.execute(
            "SELECT s.id, s.merchant_id, s.amount_cents FROM settlements s"
            " JOIN payout_flags f ON f.merchant_id = s.merchant_id AND f.fast"
            " WHERE s.created_at > now() - make_interval(secs => %s)"
            " ORDER BY s.id DESC LIMIT %s",
            (RESEND_WINDOW_S, RESEND_BATCH),
        ).fetchall()
        rows.sort(key=lambda settlement: settlement[1])
        for _, merchant_id, amount in rows:
            pay(conn, merchant_id, amount)
        if rows:
            debit_house(conn, sum(amount for _, _, amount in rows))
    if rows:
        log.info("resend pass", extra={"x_settlements": len(rows)})
    return len(rows)


def main() -> None:
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    log.info("started", extra={"x_batch": BATCH, "x_payout_after_s": PAYOUT_AFTER_S})
    while running:
        try:
            with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
                while running:
                    paid = settle(conn)
                    resend(conn)
                    if paid < BATCH:
                        time.sleep(POLL_S)
        except psycopg.Error as exc:
            log.error("payout pass failed, retrying", extra={"x_error": str(exc).strip()[:300]})
            time.sleep(1)


if __name__ == "__main__":
    main()
