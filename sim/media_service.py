"""Offline replaceable-recording-media lifecycle fixture.

No device discovery, block writes, mounting, formatting, configuration secrets
or actual storage attachment. A MountProof is a trusted synthetic oracle, not
an identity inferred from a path, filesystem label or untrusted media data.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from xiaomiauto_usb.manifest import ident, sync_dir


@dataclass(frozen=True)
class Appliance:
    device: str
    wifi_profile: str
    receiver_pair: str

    def fields(self):
        return tuple(ident(x) for x in (self.device,self.wifi_profile,self.receiver_pair))


@dataclass(frozen=True)
class MountProof:
    medium: str
    fingerprint: str

    def fields(self):
        if any(type(x) is not str or not re.fullmatch(r"[0-9a-f]{32}",x)
               for x in (self.medium,self.fingerprint)):
            raise ValueError("invalid synthetic medium proof")
        return self.medium,self.fingerprint


class MediaRegistry:
    """Boot-side durable selection and last-observed per-medium state."""
    def __init__(self, root, appliance):
        root=Path(root)
        root.mkdir(mode=0o700,exist_ok=True)
        self.db=sqlite3.connect(root/"media.sqlite",timeout=10)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS appliance (
            id INTEGER PRIMARY KEY CHECK(id=1), device TEXT NOT NULL,
            wifi_profile TEXT NOT NULL, receiver_pair TEXT NOT NULL,
            selected TEXT);
          CREATE TABLE IF NOT EXISTS media (
            id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL,
            generation INTEGER UNIQUE NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('commissioning','ready','cancelled')),
            cursor TEXT, pending INTEGER CHECK(pending>=0));
          CREATE UNIQUE INDEX IF NOT EXISTS one_commission
            ON media(state) WHERE state='commissioning';
        """)
        fields=appliance.fields()
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                self.db.execute("INSERT OR IGNORE INTO appliance VALUES(1,?,?,?,NULL)",fields)
                if self.db.execute("SELECT device,wifi_profile,receiver_pair FROM appliance WHERE id=1").fetchone()!=fields:
                    raise ValueError("synthetic appliance identity mismatch")
            sync_dir(root)
            sync_dir(root.parent)
        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def appliance(self):
        return Appliance(*self.db.execute("SELECT device,wifi_profile,receiver_pair FROM appliance WHERE id=1").fetchone())

    def _selected(self):
        return self.db.execute("SELECT selected FROM appliance WHERE id=1").fetchone()[0]

    def _medium(self, proof):
        token,fingerprint=proof.fields()
        return self.db.execute("SELECT generation,state,cursor,pending FROM media WHERE id=? AND fingerprint=?",
                               (token,fingerprint)).fetchone()

    def state(self, proof):
        if proof is None:
            return "missing"
        row=self._medium(proof)
        if not row:
            return "unrecognized"
        if row[1]!="ready":
            return row[1]
        return "ready" if self._selected()==proof.medium else "inactive"

    def inventory(self):
        """Last observed summaries only, never a live count for absent media."""
        return [dict(zip(("medium","generation","state","cursor","last_pending"),r))
                for r in self.db.execute("SELECT id,generation,state,cursor,pending FROM media ORDER BY generation")]

    def begin_commission(self, proof, *, service_verified):
        """Explicit owner-authorized safe service; no format or implicit select."""
        if service_verified is not True:
            return False
        token,fingerprint=proof.fields()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self._medium(proof)
            if row:
                if row[1]!="cancelled":
                    return row[1]=="commissioning"
                if self.db.execute("SELECT 1 FROM media WHERE state='commissioning'").fetchone():
                    return False
                self.db.execute("UPDATE appliance SET selected=NULL WHERE id=1")
                self.db.execute("UPDATE media SET state='commissioning' WHERE id=?",(token,))
                return True
            if self.db.execute("""SELECT 1 FROM media WHERE id=? OR fingerprint=? OR state='commissioning'""",
                               (token,fingerprint)).fetchone():
                return False
            generation=self.db.execute("SELECT COALESCE(MAX(generation),0)+1 FROM media").fetchone()[0]
            self.db.execute("UPDATE appliance SET selected=NULL WHERE id=1")
            self.db.execute("INSERT INTO media VALUES(?,?,?,'commissioning',NULL,NULL)",(token,fingerprint,generation))
        return True

    def commit_commission(self, proof, *, ready_verified):
        """Reconcile an exact validated candidate before selection, atomically."""
        if ready_verified is not True:
            return False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self._medium(proof)
            if not row:
                return False
            if row[1]=="ready":
                return self._selected()==proof.medium
            if row[1]!="commissioning":
                return False
            self.db.execute("UPDATE media SET state='ready' WHERE id=?",(proof.medium,))
            self.db.execute("UPDATE appliance SET selected=? WHERE id=1",(proof.medium,))
        return True

    def cancel_commission(self, proof, *, service_verified):
        if service_verified is not True:
            return False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self._medium(proof)
            if not row or row[1]!="commissioning":
                return False
            self.db.execute("UPDATE media SET state='cancelled' WHERE id=?",(proof.medium,))
        return True

    def select_known(self, proof, *, service_verified):
        if service_verified is not True:
            return False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row=self._medium(proof)
            if not row or row[1]!="ready" or self.db.execute(
                    "SELECT 1 FROM media WHERE state='commissioning'").fetchone():
                return False
            self.db.execute("UPDATE appliance SET selected=? WHERE id=1",(proof.medium,))
        return True

    def remember_scan(self, proof, cursor, pending):
        """Persist a last-observed summary after the independently verified scan."""
        ident(cursor)
        if type(pending) is not int or not 0 <= pending < 2**63:
            raise ValueError("invalid synthetic pending count")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.state(proof)!="ready":
                return False
            self.db.execute("UPDATE media SET cursor=?,pending=? WHERE id=?",(cursor,pending,proof.medium))
        return True

    def remember_pending(self, proof, pending):
        """Transfer summary must not move the independent scan cursor."""
        if type(pending) is not int or not 0 <= pending < 2**63:
            raise ValueError("invalid synthetic pending count")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.state(proof)!="ready":
                return False
            self.db.execute("UPDATE media SET pending=? WHERE id=?",(pending,proof.medium))
        return True

    def event_id(self, proof, original_event):
        """Reference v1-compatible namespace: stable appliance, medium-bound event."""
        if self.state(proof)!="ready":
            raise PermissionError("synthetic medium is not selected")
        record=json.dumps(["xiaomiauto-media-event-v1",*proof.fields(),ident(original_event)],
                          separators=(",",":")).encode()
        return hashlib.sha256(record).hexdigest()
