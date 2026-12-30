"""Durable enrollment state fixture, with a synthetic proof-verification oracle.

No real credential, enrollment secret, cryptographic handshake or transport.
Public opaque fixture identifiers are not bearer tokens. The caller in these
tests supplies already verified identity/binding evidence; it is not a security
boundary or a production API.
"""
from dataclasses import dataclass
from pathlib import Path
import secrets
import sqlite3

from sim.paired_transport import Mode
from xiaomiauto_usb.manifest import ident, sync_dir


@dataclass(frozen=True)
class Binding:
    device: str
    receiver: str
    mode: Mode
    destination: str
    version: int = 1

    def fields(self):
        if not isinstance(self.mode, Mode) or type(self.version) is not int or self.version != 1:
            raise ValueError("unsupported synthetic profile/version")
        return (ident(self.device), ident(self.receiver), self.mode.name,
                ident(self.destination), self.version)


@dataclass(frozen=True)
class Pair:
    identifier: str
    generation: int
    binding: Binding


def _opaque(value):
    if (not isinstance(value, str) or len(value) != 32 or
            any(ch not in "0123456789abcdef" for ch in value)):
        raise ValueError("invalid synthetic opaque identifier")
    return value


class EnrollmentStore:
    """Serialize one active generation per device and retire an invite atomically."""
    def __init__(self, root):
        root = Path(root)
        root.mkdir(mode=0o700, exist_ok=True)
        self.db = sqlite3.connect(root / "enrollment.sqlite", timeout=10)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS clock (id INTEGER PRIMARY KEY CHECK(id=1), high INTEGER);
            INSERT OR IGNORE INTO clock VALUES (1,0);
            CREATE TABLE IF NOT EXISTS invitations (
                id TEXT PRIMARY KEY, device TEXT NOT NULL, receiver TEXT NOT NULL,
                mode TEXT NOT NULL, destination TEXT NOT NULL, version INTEGER NOT NULL,
                expiry INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('pending','retired','cancelled')),
                pair_id TEXT, attempt TEXT);
            CREATE TABLE IF NOT EXISTS pairs (
                id TEXT PRIMARY KEY, device TEXT NOT NULL, receiver TEXT NOT NULL,
                mode TEXT NOT NULL, destination TEXT NOT NULL, version INTEGER NOT NULL,
                generation INTEGER NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
                UNIQUE(device,generation));
            CREATE UNIQUE INDEX IF NOT EXISTS one_active ON pairs(device) WHERE active=1;
        """)
        self.db.commit()
        sync_dir(root)
        sync_dir(root.parent)

    def close(self):
        self.db.close()

    def _begin(self, now):
        if type(now) is not int or not 0 <= now < 2**63:
            raise ValueError("invalid trusted synthetic clock")
        self.db.execute("BEGIN IMMEDIATE")
        high = self.db.execute("SELECT high FROM clock WHERE id=1").fetchone()[0]
        if now < high:
            raise ValueError("synthetic clock rollback")
        self.db.execute("UPDATE clock SET high=? WHERE id=1", (now,))

    def issue(self, binding, now, ttl):
        fields = binding.fields()
        if (type(now) is not int or type(ttl) is not int or
                not 0 < ttl <= 3600 or now + ttl >= 2**63):
            raise ValueError("invalid synthetic invitation lifetime")
        with self.db:
            self._begin(now)
            if self.db.execute("SELECT 1 FROM pairs WHERE device=? AND active=1", (binding.device,)).fetchone():
                return None
            if self.db.execute("""SELECT 1 FROM invitations WHERE device=?
                    AND state='pending' AND expiry>?""", (binding.device, now)).fetchone():
                return None
            invitation = secrets.token_hex(16)
            self.db.execute("INSERT INTO invitations VALUES (?,?,?,?,?,?,?,'pending',NULL,NULL)",
                            (invitation, *fields, now + ttl))
        return invitation

    def activate_verified(self, invitation, binding, pair_id, attempt, now):
        """Oracle-approved synthetic activation; exact retry is idempotent.

        In real enrollment a fresh proof would be required before every call;
        no identifier in this fixture is sufficient to authenticate a peer.
        """
        invitation, pair_id, attempt = map(_opaque, (invitation, pair_id, attempt))
        fields = binding.fields()
        with self.db:
            self._begin(now)
            row = self.db.execute("""SELECT device,receiver,mode,destination,version,
                    expiry,state,pair_id,attempt FROM invitations WHERE id=?""", (invitation,)).fetchone()
            if not row or row[:5] != fields or now >= row[5] or row[6] == "cancelled":
                return None
            if row[6] == "retired":
                if row[7:] != (pair_id, attempt):
                    return None
                return self._active(pair_id, binding)
            # Do not implicitly replace an existing pair or reuse an identifier.
            if self.db.execute("SELECT 1 FROM pairs WHERE id=? OR (device=? AND active=1)",
                               (pair_id, binding.device)).fetchone():
                return None
            generation = self.db.execute("SELECT COALESCE(MAX(generation),0)+1 FROM pairs WHERE device=?",
                                         (binding.device,)).fetchone()[0]
            self.db.execute("INSERT INTO pairs VALUES (?,?,?,?,?,?,?,1)", (pair_id, *fields, generation))
            self.db.execute("UPDATE invitations SET state='retired',pair_id=?,attempt=? WHERE id=?",
                            (pair_id, attempt, invitation))
            # Retire atomically with pair activation; no ACK before commit.
        return Pair(pair_id, generation, binding)

    def _active(self, pair_id, binding):
        row = self.db.execute("""SELECT device,receiver,mode,destination,version,generation
                                 FROM pairs WHERE id=? AND active=1""", (pair_id,)).fetchone()
        if not row or row[:5] != binding.fields():
            return None
        return Pair(pair_id, row[5], binding)

    def reconcile_verified(self, pair_id, binding):
        """A fresh oracle-verified pair proof can recover a lost activation ACK."""
        return self._active(_opaque(pair_id), binding)

    def authorized(self, pair):
        """Check the active generation on every synthetic archive operation."""
        return (type(pair) is Pair and type(pair.generation) is int and pair.generation > 0
                and self._active(_opaque(pair.identifier), pair.binding) == pair)

    def cancel(self, invitation, now):
        with self.db:
            self._begin(now)
            result = self.db.execute("""UPDATE invitations SET state='cancelled'
                                        WHERE id=? AND state='pending'""", (_opaque(invitation),))
        return result.rowcount == 1

    def revoke(self, pair):
        """Owner-side state transition for exactly the specified generation."""
        if type(pair) is not Pair or type(pair.generation) is not int or pair.generation <= 0:
            raise ValueError("invalid synthetic pair generation")
        fields = pair.binding.fields()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            result = self.db.execute("""UPDATE pairs SET active=0 WHERE id=? AND device=? AND receiver=?
                                    AND mode=? AND destination=? AND version=? AND generation=? AND active=1""",
                                    (_opaque(pair.identifier), *fields, pair.generation))
        return result.rowcount == 1
