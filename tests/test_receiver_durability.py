"""Faults at receiver persistence boundaries; ordinary files, not power cuts."""
import base64
import errno
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from xiaomiauto_usb import receiver
from xiaomiauto_usb.manifest import digest, verify
from sim.model import encode, manifest


class ReceiverDurability(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "nas"
        self.name = "nested/clip.mp4"
        self.data = b"synthetic recording"
        self.body = encode(manifest("test", {self.name: self.data}))
        self.dest = self.root / "staging" / "demo" / "test"
        self.final = self.root / "archive" / "demo" / "test"
        self.part = self.dest / self.name

    def req(self, op, **kw):
        return {"op": op, "manifest": base64.b64encode(self.body).decode(), **kw}

    def put(self, data=None, offset=0):
        return self.req("put", name=self.name, offset=offset,
                        data=base64.b64encode(self.data if data is None else data).decode())

    def serve(self, *requests):
        inp = io.BytesIO(b"".join(json.dumps(r).encode()+b"\n" for r in requests))
        out = io.BytesIO()
        receiver.serve(self.root, inp, out)
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def fail_part_sync(self, attempts):
        """Fail only payload inode fsync, not the marker or directories."""
        real = os.fsync
        count = 0
        def fault(fd):
            nonlocal count
            if self.part.exists():
                a, b = os.fstat(fd), self.part.stat()
                if (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino):
                    count += 1
                    if count <= attempts:
                        self.assertFalse(self.final.exists())
                        raise OSError(errno.EIO, "injected file fsync")
            return real(fd)
        return patch("xiaomiauto_usb.receiver.os.fsync", side_effect=fault)

    def test_status_reestablishes_persistence_after_failed_append(self):
        with self.fail_part_sync(2):
            replies = self.serve(self.put(), self.req("status"), self.req("status"),
                                 self.req("commit"))
        self.assertEqual(replies[:2], [{"state": "error"}]*2)
        self.assertEqual(replies[2], {"state": "pending", "offsets": {self.name: len(self.data)}})
        self.assertEqual(replies[3], {"state": "receipt", "receipt": digest(self.body)})
        self.assertEqual(verify(self.final), self.body)

    def test_commit_never_publishes_unsynced_visible_tail(self):
        with self.fail_part_sync(2):
            replies = self.serve(self.put(), self.req("commit"), self.req("commit"))
        self.assertEqual(replies[:2], [{"state": "error"}]*2)
        self.assertEqual(replies[2]["state"], "receipt")
        self.assertEqual(verify(self.final), self.body)

    def test_reused_offset_requires_directory_durability(self):
        real = receiver.sync_dir
        failed = 0
        def fault(path):
            nonlocal failed
            if path == self.part.parent and self.part.exists() and failed < 2:
                failed += 1
                raise OSError(errno.EIO, "injected file parent fsync")
            return real(path)
        with patch("xiaomiauto_usb.receiver.sync_dir", side_effect=fault):
            replies = self.serve(self.put(), self.put(), self.put(), self.req("commit"))
        self.assertEqual(failed, 2)
        self.assertEqual(replies[:2], [{"state": "error"}]*2)
        self.assertEqual(replies[2], {"state": "offset", "offset": len(self.data)})
        self.assertEqual(replies[3]["state"], "receipt")
        self.assertEqual((self.final/self.name).read_bytes(), self.data)

    def test_failed_marker_sync_and_process_restart(self):
        real = receiver.sync_dir
        failed = False
        def fault(path):
            nonlocal failed
            if path == self.dest and (self.dest/"manifest.json").exists() and not failed:
                failed = True
                raise OSError(errno.EIO, "injected marker rename fsync")
            return real(path)
        with patch("xiaomiauto_usb.receiver.sync_dir", side_effect=fault):
            self.assertEqual(self.serve(self.put()), [{"state":"error"}])
        self.assertTrue(failed)
        self.assertFalse(self.part.exists())
        # New process must sync the visible marker and accept the retry.
        self.assertEqual(self.serve(self.put(), self.req("commit"))[-1]["state"], "receipt")
        self.assertEqual(verify(self.final), self.body)

    def test_receipt_retries_after_parent_sync_failure(self):
        real = receiver.sync_dir
        failed = 0
        synced = []
        def fault(path):
            nonlocal failed
            if self.final.exists():
                synced.append(path)
                if path == self.final.parent and failed < 2:
                    failed += 1
                    raise OSError(errno.EIO, "injected archive parent fsync")
            return real(path)
        with patch("xiaomiauto_usb.receiver.sync_dir", side_effect=fault):
            self.assertEqual(self.serve(self.put(), self.req("commit"))[-1], {"state":"error"})
            self.assertEqual(self.serve(self.req("status")), [{"state":"error"}])
            self.assertEqual(self.serve(self.req("status"))[0],
                             {"state":"receipt", "receipt":digest(self.body)})
        self.assertIn(self.dest.parent, synced)
        self.assertEqual(len(list(self.final.parent.iterdir())), 1)
        self.assertEqual(verify(self.final), self.body)

    def test_steady_put_syncs_only_payload_parent_and_not_whole_tree(self):
        r = receiver.Receiver(self.root)
        first, second = self.data[:5], self.data[5:]
        self.assertEqual(r.request(self.put(first)), {"state":"offset", "offset":len(first)})
        with patch("xiaomiauto_usb.receiver.sync_dir", wraps=receiver.sync_dir) as synced:
            self.assertEqual(r.request(self.put(second, len(first))),
                             {"state":"offset", "offset":len(self.data)})
        self.assertEqual([call.args[0] for call in synced.call_args_list], [self.part.parent])
        self.assertEqual(r.request(self.req("commit"))["state"], "receipt")
        self.assertEqual(verify(self.final), self.body)
