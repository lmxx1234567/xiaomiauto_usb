import base64
import contextlib
import json
import secrets
import socket
import tempfile
import threading
import unittest
from pathlib import Path

from bench.binary_framing import fixture
from sim.paired_archive import (HANDSHAKE_BYTES, REQUEST_OVERHEAD, RESPONSE_BOUND,
                                MAX_REQUEST, REQUEST, RESPONSE, PairedClient,
                                authenticated_receiver, read_envelope, read_exact, send)
from sim.paired_transport import Mode, Path as Route, ReceiverModel
from sim.paired_meter import StreamMeter
from xiaomiauto_usb.framing import encode_request
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.receiver import MAX_FRAME, Receiver


class TestPairedArchive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.view, self.body = fixture(self.root, 4)
        self.queue = Queue(self.root / "queue")
        self.addCleanup(self.queue.db.close)
        self.queue.observe(self.view, "one")
        self.assertEqual(self.queue.observe(self.view, "two")["staged"], 1)
        self.nas = self.root / "nas"
        self.receiver = Receiver(self.nas, large_chunks=True, wide_binary=True)
        self.path = Route(Mode.SUBNET, b"synthetic-destination", 1)
        self.key = secrets.token_bytes(32)
        self.pair = b"fixture-pair"
        self.model = ReceiverModel(self.pair, self.key, self.path.mode, self.path.destination)
        self.errors = []

    @contextlib.contextmanager
    def connection(self, *, key=None, reply_hook=None, meter=None):
        local, remote = socket.socketpair()
        def serve():
            with remote:
                try:
                    authenticated_receiver(remote, self.model, lambda: self.path,
                                           self.receiver, "demo", reply_hook=reply_hook)
                except Exception as exc:
                    self.errors.append(exc)
        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            client = PairedClient(local, lambda: self.path, self.pair, self.key if key is None else key, meter=meter)
            try:
                yield client
            finally:
                client.close()
        finally:
            local.close()
            thread.join(timeout=6)
            self.assertFalse(thread.is_alive(), "synthetic receiver failed to stop")
            self.assertFalse(self.model.sessions)
            self.assertFalse(self.model.pending)

    def transfer(self, client, **kwargs):
        return self.queue.transfer(client, **({"quota": 50_000_000, "allow": True,
            "binary_frames": True, "large_chunks": True, "wide_binary": True} | kwargs))

    def req(self, op, *, body=None, **fields):
        return encode_request({"op": op, "manifest": base64.b64encode(
            self.body if body is None else body).decode(), **fields}, wide_binary=True)

    def unchanged(self):
        self.assertFalse(any((self.nas / "staging").iterdir()))
        self.assertFalse(any((self.nas / "archive").iterdir()))
        self.assertEqual(self.queue.status()["pending"], 1)

    def restore(self):
        target = self.root / "restored"
        Receiver(self.nas).restore("demo", "transfer", target)
        self.assertEqual(verify(target), self.body)
        self.assertEqual(self.queue.status()["pending"], 0)

    def test_tcp_socket_refused_without_opening_listener(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            with self.assertRaises(ValueError):
                PairedClient(sock, lambda: self.path, self.pair, self.key)
        self.unchanged()

    def test_actual_wide_transfer_and_independent_restore(self):
        with self.connection() as client:
            self.assertEqual(self.transfer(client), "verified")
        self.assertFalse(self.errors)
        self.restore()

    def test_wrong_server_key_never_reaches_receiver(self):
        with self.assertRaises(PermissionError):
            with self.connection(key=secrets.token_bytes(32)):
                self.fail("wrong key authenticated")
        self.unchanged()
        self.assertEqual(self.model.received, 0)

    def test_authenticated_foreign_manifest_rejected_before_mutation(self):
        foreign = json.loads(self.body)
        foreign["device"] = "other"
        with self.connection() as client:
            with self.assertRaises(EOFError):
                client.request(self.req("status", body=json.dumps(foreign).encode()))
        self.unchanged()
        self.assertIsInstance(self.errors[-1], PermissionError)

    def test_tampered_stream_never_reaches_receiver(self):
        valid = self.req("status")
        with self.connection() as client:
            sequence, mac = client.model.request(self.path, valid)
            changed = valid[:-1] + bytes([valid[-1] ^ 1])
            send(client.sock, REQUEST.pack(sequence, len(changed)), changed, mac)
            self.assertIsNone(read_exact(client.sock, 1, clean_eof=True))
        self.unchanged()
        self.assertIsInstance(self.errors[-1], PermissionError)

    def test_signed_frame_with_trailing_bytes_is_rejected(self):
        with self.connection() as client:
            with self.assertRaises(EOFError):
                client.request(self.req("status") + b"x")
        self.unchanged()
        self.assertIsInstance(self.errors[-1], ValueError)

    def test_oversized_envelope_rejected_before_body(self):
        with self.connection() as client:
            send(client.sock, REQUEST.pack(1, MAX_REQUEST + 1))
            self.assertIsNone(read_exact(client.sock, 1, clean_eof=True))
        self.unchanged()
        self.assertIsInstance(self.errors[-1], ValueError)

    def test_truncated_envelope_never_reaches_receiver(self):
        with self.connection() as client:
            send(client.sock, REQUEST.pack(1, 100), b"short")
            client.sock.shutdown(socket.SHUT_WR)
            self.assertIsNone(read_exact(client.sock, 1, clean_eof=True))
        self.unchanged()
        self.assertIsInstance(self.errors[-1], EOFError)

    def test_replayed_put_does_not_append_twice(self):
        data = (self.view / "transfer" / "front.mp4").read_bytes()[:1024]
        frame = self.req("put", name="front.mp4", offset=0, data=data)
        with self.connection() as client:
            self.assertEqual(client.request(self.req("status"))["state"], "pending")
            sequence, mac = client.model.request(self.path, frame)
            send(client.sock, REQUEST.pack(sequence, len(frame)), frame, mac)
            _, answer, proof = read_envelope(client.sock, RESPONSE, MAX_FRAME)
            self.assertTrue(client.model.acknowledge(self.path, answer, proof))
            self.assertEqual(json.loads(answer)["offset"], len(data))
            send(client.sock, REQUEST.pack(sequence, len(frame)), frame, mac)
            self.assertIsNone(read_exact(client.sock, 1, clean_eof=True))
        part = self.nas / "staging" / "demo" / "transfer" / "front.mp4"
        self.assertEqual(part.read_bytes(), data)
        self.assertIsInstance(self.errors[-1], PermissionError)

    def test_forged_durable_receipt_is_not_accepted_and_fresh_status_reconciles(self):
        def forged(operation, result, mac):
            return (result + b" ", mac) if operation == "commit" else (result, mac)
        with self.connection(reply_hook=forged) as client:
            self.assertEqual(self.transfer(client), "transport_error")
        self.assertEqual(self.queue.status()["pending"], 1)
        self.assertEqual(verify(self.nas / "archive" / "demo" / "transfer"), self.body)
        charged = self.queue.status()["usage"][0]["payload_attempted"]
        with self.connection() as client:
            self.assertEqual(self.transfer(client), "verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"], charged)
        self.restore()

    def test_lost_durable_receipt_requires_fresh_proof_and_preserves_pending(self):
        def drop(operation, result, mac):
            return None if operation == "commit" else (result, mac)
        with self.connection(reply_hook=drop) as client:
            self.assertEqual(self.transfer(client), "transport_error")
        self.assertEqual(self.queue.status()["pending"], 1)
        charged = self.queue.status()["usage"][0]["payload_attempted"]
        with self.connection() as client:
            self.assertEqual(self.transfer(client), "verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"], charged)
        self.restore()

    def test_lost_put_ack_resumes_from_synced_offset(self):
        def drop(operation, result, mac):
            return None if operation == "put" else (result, mac)
        with self.connection(reply_hook=drop) as client:
            self.assertEqual(self.transfer(client), "transport_error")
        self.assertEqual(self.queue.status()["pending"], 1)
        staged = self.nas / "staging" / "demo" / "transfer" / "front.mp4"
        self.assertGreater(staged.stat().st_size, 0)
        with self.connection() as client:
            self.assertEqual(self.transfer(client), "verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"], 4 * 1048576)
        self.restore()

    def test_revocation_blocks_authenticated_connection(self):
        with self.connection() as client:
            self.model.revoke()
            with self.assertRaises(EOFError):
                client.request(self.req("status"))
        self.unchanged()
        self.assertIsInstance(self.errors[-1], PermissionError)

    def test_path_generation_change_prevents_sending_application_frame(self):
        with self.connection() as client:
            self.path = Route(self.path.mode, self.path.destination, 2)
            with self.assertRaises(PermissionError):
                client.request(self.req("status"))
        self.unchanged()
        self.assertEqual(self.model.received, 0)

    def meter(self, quota):
        meter = StreamMeter(self.root / "meter", "2020-01", quota)
        self.addCleanup(meter.close)
        return meter

    def test_stream_quota_blocks_before_any_handshake_byte(self):
        meter = self.meter(sum(HANDSHAKE_BYTES) - 1)
        with self.assertRaises(PermissionError):
            with self.connection(meter=meter):
                self.fail("handshake should not start")
        self.assertEqual(meter.usage(), (0, 0))
        self.assertFalse(self.model.used_nonces)
        self.unchanged()

    def test_stream_quota_blocks_before_archive_request(self):
        frame = self.req("status")
        quota = sum(HANDSHAKE_BYTES) + len(frame) + REQUEST_OVERHEAD + RESPONSE_BOUND - 1
        meter = self.meter(quota)
        with self.connection(meter=meter) as client:
            self.assertEqual(client.request(frame)["state"], "quota")
        self.assertEqual(meter.usage(), HANDSHAKE_BYTES)
        self.assertEqual(self.model.received, 0)
        self.unchanged()

    def test_stream_ledger_write_failure_blocks_request_and_preserves_queue(self):
        meter = self.meter(50_000_000)
        with self.connection(meter=meter) as client:
            meter.db.execute("PRAGMA query_only=ON")
            self.assertEqual(self.transfer(client), "transport_error")
        self.assertEqual(meter.usage(), HANDSHAKE_BYTES)
        self.assertEqual(self.model.received, 0)
        self.unchanged()

    def test_stream_meter_success_restore_and_full_conservative_charge(self):
        meter = self.meter(50_000_000)
        with self.connection(meter=meter) as client:
            self.assertEqual(self.transfer(client), "verified")
        usage = self.queue.status()["usage"][0]
        outbound, inbound = meter.usage()
        count = self.model.received
        self.assertEqual(outbound, HANDSHAKE_BYTES[0] +
                         usage["framed_request_bytes"] + count * REQUEST_OVERHEAD)
        self.assertEqual(inbound, HANDSHAKE_BYTES[1] + count * RESPONSE_BOUND)
        self.restore()

    def test_lost_reply_reconnect_spends_fresh_budget(self):
        meter = self.meter(50_000_000)
        def drop(operation, result, mac):
            return None if operation == "commit" else (result, mac)
        with self.connection(meter=meter, reply_hook=drop) as client:
            self.assertEqual(self.transfer(client), "transport_error")
        before = meter.usage()
        reopened = self.meter(50_000_000)
        self.assertEqual(reopened.usage(), before)
        status = self.req("status")
        with self.connection(meter=reopened) as client:
            self.assertEqual(self.transfer(client), "verified")
        # A new handshake and one durable status receipt; no payload retransmit.
        self.assertEqual(reopened.usage(),
                         (before[0] + HANDSHAKE_BYTES[0] + len(status) + REQUEST_OVERHEAD,
                          before[1] + HANDSHAKE_BYTES[1] + RESPONSE_BOUND))
        self.restore()

    def test_application_quota_prevents_frame_not_handshake(self):
        with self.connection() as client:
            self.assertEqual(self.transfer(client, quota=0), "quota")
        self.unchanged()
        self.assertEqual(self.model.received, 0)


if __name__ == "__main__":
    unittest.main()
