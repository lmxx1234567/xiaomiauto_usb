"""Offline model of a paired binary transport's control-plane invariants.

No sockets, real keys, persistent state, Tailscale integration or data writes.
The injected Path is evidence from a hypothetical trusted route-enforcement
adapter, not a route lookup or a security boundary by itself.
"""
from dataclasses import dataclass
from enum import Enum, auto
import hashlib
import hmac
import struct


class Mode(Enum):
    TAILNET = auto()
    SUBNET = auto()
    APPROVED_LAN = auto()


@dataclass(frozen=True)
class Path:
    mode: Mode
    destination: bytes
    generation: int


def tag(key, domain, *parts):
    """Length-bound transcript with distinct ASCII role/domain labels."""
    mac = hmac.new(key, digestmod=hashlib.sha256)
    for part in (b"XUB-paired-model-1", domain, *parts):
        mac.update(struct.pack("!I", len(part)))
        mac.update(part)
    return mac.digest()


def same(left, right):
    return hmac.compare_digest(left, right)


def transcript(path, pair, client_nonce, server_nonce):
    if len(client_nonce) != 32 or len(server_nonce) != 32:
        raise ValueError("Invalid synthetic nonce")
    return (path.mode.name.encode(), path.destination, pair, client_nonce, server_nonce)


@dataclass(frozen=True)
class Challenge:
    server_nonce: bytes
    proof: bytes


class ReceiverModel:
    """One paired generation per model; revocation invalidates all sessions."""

    def __init__(self, pair, key, mode, destination):
        if len(key) != 32:
            raise ValueError("Expected synthetic 256-bit pairing key")
        self.pair, self.key = pair, key
        self.mode, self.destination = mode, destination
        self.pending = {}
        self.used_nonces = set()
        self.sessions = {}
        self.revoked = False
        self.received = 0

    def _allowed(self, path):
        return (not self.revoked and path.mode is self.mode
                and path.destination == self.destination)

    def challenge(self, path, pair, client_nonce, server_nonce):
        if not self._allowed(path) or pair != self.pair or server_nonce in self.used_nonces:
            return None
        fields = transcript(path, pair, client_nonce, server_nonce)
        self.used_nonces.add(server_nonce)
        self.pending[server_nonce] = (path, fields)
        return Challenge(server_nonce, tag(self.key, b"server-proof", *fields))

    def authorize(self, path, server_nonce, proof):
        candidate = self.pending.pop(server_nonce, None)
        if not candidate or not self._allowed(path) or path != candidate[0]:
            return None
        fields = candidate[1]
        if not same(proof, tag(self.key, b"client-proof", *fields)):
            return None
        self.sessions[server_nonce] = (path, fields, 0)
        return tag(self.key, b"authorized", *fields)

    def receive(self, path, server_nonce, sequence, frame, proof):
        session = self.sessions.pop(server_nonce, None)
        if not session or not self._allowed(path) or path != session[0]:
            return None
        _, fields, previous = session
        if type(sequence) is not int or sequence != previous + 1 or sequence > 2**64-1:
            return None
        seq = sequence.to_bytes(8, "big")
        if not same(proof, tag(self.key, b"request", *fields, seq, frame)):
            return None
        # Placeholder for a *durable receiver result*, not an archive receipt.
        self.received += 1
        result = b"synthetic-accepted"
        self.sessions[server_nonce] = (path, fields, sequence)
        return result, tag(self.key, b"response", *fields, seq, hashlib.sha256(frame).digest(), result)

    def revoke(self):
        self.revoked = True
        self.pending.clear()
        self.sessions.clear()


class SenderModel:
    def __init__(self, path, pair, key, client_nonce):
        self.path, self.pair, self.key = path, pair, key
        self.client_nonce = client_nonce
        self.fields = None
        self.server_nonce = None
        self.sequence = 0
        self.pending = None
        self.activated = False
        self.closed = False

    def close(self):
        self.fields = self.pending = None
        self.activated = False
        self.closed = True

    def _path(self, path):
        if path != self.path:
            self.close()
        return not self.closed

    def accept(self, path, challenge):
        if not self._path(path) or self.fields is not None:
            return None
        fields = transcript(path, self.pair, self.client_nonce, challenge.server_nonce)
        if not same(challenge.proof, tag(self.key, b"server-proof", *fields)):
            return None
        self.fields = fields
        self.server_nonce = challenge.server_nonce
        return tag(self.key, b"client-proof", *fields)

    def activate(self, path, proof):
        if not self._path(path) or self.fields is None or self.activated:
            return False
        if not isinstance(proof, bytes) or not same(proof, tag(self.key, b"authorized", *self.fields)):
            self.close()
            return False
        self.activated = True
        return True

    def request(self, path, frame):
        if not self._path(path) or not self.activated or self.pending is not None:
            return None
        self.sequence += 1
        seq = self.sequence.to_bytes(8, "big")
        self.pending = hashlib.sha256(frame).digest()
        return self.sequence, tag(self.key, b"request", *self.fields, seq, frame)

    def acknowledge(self, path, result, proof):
        if not self._path(path) or self.fields is None or self.pending is None:
            return False
        seq = self.sequence.to_bytes(8, "big")
        expected = tag(self.key, b"response", *self.fields, seq, self.pending, result)
        self.pending = None
        if same(proof, expected):
            return True
        self.close()
        return False
