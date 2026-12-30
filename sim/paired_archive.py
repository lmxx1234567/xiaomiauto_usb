"""Socketpair-only integration proof for the offline pairing model.

No network listener, real pairing, persisted keys, or production transport.
The injected Path remains an oracle, not kernel path evidence. The callback
uses the actual durable receiver only after authentication and namespace check.
"""
import base64
import io
import json
import secrets
import socket
import sqlite3
import struct
import time

from sim.paired_transport import Challenge, SenderModel
from xiaomiauto_usb.framing import MAX_HEADER, PREFIX, VERSION, read_request
from xiaomiauto_usb.manifest import WIDE_BINARY_CHUNK, parse, unique_object
from xiaomiauto_usb.receiver import MAX_FRAME

REQUEST = struct.Struct("!QI")  # sequence, frame length; model MAC follows frame
RESPONSE = struct.Struct("!I")  # result length; model MAC follows result
MAX_REQUEST = PREFIX.size + MAX_HEADER + WIDE_BINARY_CHUNK
TIMEOUT = 5
HANDSHAKE_BYTES = (64, 96)
REQUEST_OVERHEAD = REQUEST.size + 32
RESPONSE_BOUND = RESPONSE.size + MAX_FRAME + 32


def read_exact(sock, size, *, deadline=None, clean_eof=False):
    deadline = time.monotonic() + TIMEOUT if deadline is None else deadline
    data = bytearray()
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("synthetic paired stream timeout")
        sock.settimeout(remaining)
        block = sock.recv(size - len(data))
        if not block:
            if clean_eof and not data:
                return None
            raise EOFError("truncated synthetic paired stream")
        data.extend(block)
    return bytes(data)


def read_envelope(sock, prefix, maximum, *, clean_eof=False):
    deadline = time.monotonic() + TIMEOUT
    raw = read_exact(sock, prefix.size, deadline=deadline, clean_eof=clean_eof)
    if raw is None:
        return None
    fields = prefix.unpack(raw)
    size = fields[-1]
    if not 0 < size <= maximum:
        raise ValueError("invalid synthetic paired frame length")
    return fields[:-1], read_exact(sock, size, deadline=deadline), read_exact(sock, 32, deadline=deadline)


def send(sock, *blocks):
    # One deadline per complete message. No unbounded write or framing.
    deadline = time.monotonic() + TIMEOUT
    for block in blocks:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("synthetic paired stream timeout")
        sock.settimeout(remaining)
        sock.sendall(block)


def _require_socketpair(sock):
    # No TCP or filesystem-addressed Unix-domain sockets are supported by
    # this fixture. Socketpair endpoints are unnamed.
    if sock.family != socket.AF_UNIX or sock.getsockname() or sock.getpeername():
        raise ValueError("requires an unnamed local socketpair")


def authenticated_receiver(sock, model, path_provider, receiver, device, *, reply_hook=None):
    """Serve one synthetic preassigned pairing on an already connected socket."""
    _require_socketpair(sock)
    client_nonce = read_exact(sock, 32)
    server_nonce = secrets.token_bytes(32)
    try:
        _session(sock, model, path_provider, receiver, device, client_nonce, server_nonce, reply_hook)
    finally:
        model.pending.pop(server_nonce, None)
        model.sessions.pop(server_nonce, None)


def _session(sock, model, path_provider, receiver, device, client_nonce, server_nonce, reply_hook):
    path = path_provider()
    challenge = model.challenge(path, model.pair, client_nonce, server_nonce)
    if challenge is None:
        raise PermissionError("pairing challenge denied")
    send(sock, challenge.server_nonce, challenge.proof)
    proof = read_exact(sock, 32)
    authorized = model.authorize(path_provider(), server_nonce, proof)
    if authorized is None:
        raise PermissionError("pairing authorization denied")
    send(sock, authorized)
    while True:
        envelope = read_envelope(sock, REQUEST, MAX_REQUEST, clean_eof=True)
        if envelope is None:
            return
        (sequence,), frame, mac = envelope
        operation = None
        def process(authenticated_frame):
            nonlocal operation
            stream = io.BytesIO(authenticated_frame)
            header, payload = read_request(stream, receiver.max_chunk)
            if stream.read(1):
                raise ValueError("trailing authenticated frame bytes")
            manifest = parse(base64.b64decode(header["manifest"], validate=True))
            if manifest["device"] != device:
                raise PermissionError("manifest outside paired device scope")
            operation = header["op"]
            result = receiver.request(header, raw_data=payload if operation == "put" else None)
            return json.dumps(result | {"binary_version": VERSION}, separators=(",", ":")).encode()
        answer = model.receive(path_provider(), server_nonce, sequence, frame, mac, process=process)
        if answer is None:
            raise PermissionError("paired request rejected")
        result, proof = answer
        if not 0 < len(result) <= MAX_FRAME:
            raise ValueError("oversized synthetic response")
        if reply_hook is not None:
            # Test-only injection after the real durable receiver returns.
            changed = reply_hook(operation, result, proof)
            if changed is None:
                return
            result, proof = changed
        send(sock, RESPONSE.pack(len(result)), result, proof)


class PairedClient:
    """Test adapter with the same request(frame) shape as ProcessTransport."""
    def __init__(self, sock, path_provider, pair, key, *, meter=None):
        _require_socketpair(sock)
        self.sock, self.path_provider, self.meter = sock, path_provider, meter
        self.model = SenderModel(path_provider(), pair, key, secrets.token_bytes(32))
        try:
            if meter is not None and not meter.reserve(*HANDSHAKE_BYTES):
                raise PermissionError("synthetic handshake quota exhausted")
            send(sock, self.model.client_nonce)
            challenge = Challenge(read_exact(sock, 32), read_exact(sock, 32))
            proof = self.model.accept(path_provider(), challenge)
            if proof is None:
                raise PermissionError("receiver proof rejected")
            send(sock, proof)
            if not self.model.activate(path_provider(), read_exact(sock, 32)):
                raise PermissionError("authorization proof rejected")
        except BaseException:
            self.close()
            raise

    def request(self, frame):
        try:
            if not 0 < len(frame) <= MAX_REQUEST:
                raise ValueError("oversized synthetic request")
            proof = self.model.request(self.path_provider(), frame)
            if proof is None:
                raise PermissionError("paired client not authorized")
            sequence, mac = proof
            if self.meter is not None:
                try:
                    permitted = self.meter.reserve(len(frame) + REQUEST_OVERHEAD, RESPONSE_BOUND)
                except sqlite3.Error as exc:
                    raise OSError("synthetic stream reservation failed") from exc
                if not permitted:
                    self.close()
                    # Local policy result, not a remote acknowledgment or receipt.
                    return {"state": "quota", "binary_version": VERSION}
            send(self.sock, REQUEST.pack(sequence, len(frame)), frame, mac)
            _, result, response_mac = read_envelope(self.sock, RESPONSE, MAX_FRAME)
            if not self.model.acknowledge(self.path_provider(), result, response_mac):
                raise PermissionError("unverified paired response")
            return json.loads(result, object_pairs_hook=unique_object)
        except BaseException:
            self.close()
            raise

    def close(self):
        self.model.close()
        self.sock.close()
