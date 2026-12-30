"""Synthetic paired-stream accounting proof, not a carrier-byte meter."""
import datetime as dt
import sqlite3
from pathlib import Path

from xiaomiauto_usb.manifest import sync_dir


class StreamMeter:
    """One durable conservative total per period, shared across sessions.

    Reserve both directions before transmission, never refund partial or lost
    operations. The owner supplies a trusted period; no network clock input.
    """
    def __init__(self, root, period, quota):
        if (not isinstance(period, str) or len(period) != 7 or
                dt.date.fromisoformat(period + "-01").strftime("%Y-%m") != period):
            raise ValueError("invalid synthetic accounting period")
        if type(quota) is not int or not 0 <= quota < 2**63:
            raise ValueError("invalid synthetic stream quota")
        self.period, self.quota = period, quota
        root = Path(root)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(root / "stream.sqlite", timeout=10)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS usage (
            period TEXT PRIMARY KEY, outbound INTEGER NOT NULL,
            inbound INTEGER NOT NULL)""")
        self.db.commit()
        sync_dir(root)

    def reserve(self, outbound, inbound):
        if any(type(n) is not int or not 0 <= n < 2**63 for n in (outbound, inbound)):
            raise ValueError("invalid synthetic byte reservation")
        # Immediate transaction serializes competing connections/processes.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            newest = self.db.execute("SELECT MAX(period) FROM usage").fetchone()[0]
            if newest and self.period < newest:
                raise ValueError("synthetic accounting clock rollback")
            sent, received = self.db.execute(
                "SELECT outbound,inbound FROM usage WHERE period=?", (self.period,)
            ).fetchone() or (0, 0)
            if sent + received + outbound + inbound > self.quota:
                return False
            self.db.execute("""INSERT INTO usage VALUES (?,?,?)
                ON CONFLICT(period) DO UPDATE SET
                outbound=outbound+excluded.outbound, inbound=inbound+excluded.inbound""",
                (self.period, outbound, inbound))
        return True  # transaction committed, including FULL synchronous

    def usage(self):
        return self.db.execute(
            "SELECT outbound,inbound FROM usage WHERE period=?", (self.period,)
        ).fetchone() or (0, 0)

    def close(self):
        self.db.close()
