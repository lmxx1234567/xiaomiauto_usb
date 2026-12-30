import tempfile
import unittest
from pathlib import Path

from bench.snapshot_fixture import publish
from xiaomiauto_usb.daemon import Inbox
from xiaomiauto_usb.queue import Queue

class TestSnapshotFixture(unittest.TestCase):
    def test_atomic_publish_and_crashed_producer(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/"source";src.mkdir()
            (src/"data").write_bytes(b"data")
            inbox=root/"inbox";inbox.mkdir()
            queue=Queue(root/"queue")
            # Simulate crash residue: consumer ignores nonnumeric temp names.
            (inbox/".publishing-stale").mkdir()
            def fail(*args,**kwargs):
                raise OSError("injected copy failure")
            with self.assertRaises(OSError):
                publish(src,inbox,"00000000000000000001",copy=fail)
            with Inbox(queue,inbox,kind="fixture").next() as value:
                self.assertIsNone(value)
            one=publish(src,inbox,"00000000000000000001")
            self.assertTrue((one/"READY").is_file())
            (src/"data").write_bytes(b"new")
            self.assertEqual((one/"view/data").read_bytes(),b"data")
            with Inbox(queue,inbox,kind="fixture").next() as value:
                self.assertEqual(value[1],one.name)
            with self.assertRaises(ValueError):
                publish(src,inbox,one.name)
            queue.db.close()

    def test_low_space_withholds_ready_view(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/"source";src.mkdir()
            (src/"data").write_bytes(b"test")
            inbox=root/"inbox";inbox.mkdir()
            with self.assertRaises(OSError):
                publish(src,inbox,"00000000000000000001",reserve=10**18)
            self.assertEqual(list(inbox.iterdir()),[])
            self.assertEqual((src/"data").read_bytes(),b"test")
