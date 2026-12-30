"""Service provider contracts and fail-closed restart behavior."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from xiaomiauto_usb.daemon import Inbox, SIGNALS, SignalFile, run
from xiaomiauto_usb.snapshot_mount import SnapshotMountUnavailable
from contextlib import redirect_stdout
from io import StringIO
from xiaomiauto_usb.queue import Queue

class TestDaemon(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.queue=Queue(self.root/"queue")
        self.inbox=self.root/"inbox"
        self.inbox.mkdir()
        self.policy=self.root/"signals.json"

    def tearDown(self):
        self.queue.db.close()
        self.temp.cleanup()

    def test_stale_future_and_unknown_signals(self):
        file=SignalFile(self.policy,15)
        self.assertEqual(file(),{})
        for stamp in (time.time()-100,time.time()+100):
            self.policy.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":stamp}))
            self.assertEqual(file(),{})
        self.policy.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time(),"power":1}))
        self.assertNotIn("power",file())
        self.assertIs(file()["hotspot"],True)

    def publish(self,i,ready=True):
        folder=self.inbox/f"{i:020}"
        (folder/"view").mkdir(parents=True)
        (folder/"FIXTURE").touch()
        if ready: (folder/"READY").touch()
        return folder

    def test_sequence_restart_and_failed_processing(self):
        first=self.publish(1)
        second=self.publish(2)
        with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
            self.assertEqual(snap,(first/"view",first.name))
        # A failed processing context must not acknowledge the view.
        with self.assertRaises(RuntimeError):
            with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
                self.assertEqual(snap,(second/"view",second.name))
                raise RuntimeError()
        with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
            self.assertEqual(snap,(second/"view",second.name))
        with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
            self.assertIsNone(snap)

    def test_not_ready_lower_sequence(self):
        first=self.publish(1,False)
        self.publish(2)
        with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
            self.assertIsNone(snap)
        (first/"READY").touch()
        with Inbox(self.queue,self.inbox,kind="fixture").next() as snap:
            self.assertEqual(snap[1],first.name)

    def test_detached_loop_holds_sequence_even_with_healthy_signals(self):
        first=self.publish(1)
        (first/"FIXTURE").unlink()
        (first/"snapshot").mkdir()
        (first/"snapshot/disposable.img").touch()
        self.publish(2)
        with self.assertRaises(SnapshotMountUnavailable):
            with Inbox(self.queue,self.inbox).next():
                self.fail("detached backing view must not be observed")
        log=StringIO()
        with redirect_stdout(log):
            run(self.queue,Inbox(self.queue,self.inbox),lambda:dict.fromkeys(SIGNALS,True),
                lambda:self.fail("must not connect"),profile=None,quota=10000,reserve=0,iterations=1)
        self.assertEqual(json.loads(log.getvalue())["transfer"],"snapshot_mount_unavailable")
        status=self.queue.status()["status"]
        self.assertNotIn("last_snapshot_sequence",status)
        self.assertEqual(status["warning"],"snapshot_mount_unavailable")
        # Explicit fixture mode may never accept a storage snapshot.
        (first/"FIXTURE").touch()
        with self.assertRaises(SnapshotMountUnavailable):
            with Inbox(self.queue,self.inbox,kind="fixture").next():
                self.fail("loop snapshot in fixture mode")

    def test_later_ready_refused_if_earlier_publish_incomplete(self):
        (self.inbox/".publishing-00000000000000000001").mkdir()
        self.publish(2)
        with self.assertRaisesRegex(SnapshotMountUnavailable,"snapshot_publish_incomplete"):
            with Inbox(self.queue,self.inbox,kind="fixture").next():
                self.fail("must not skip unpublished earlier sequence")
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
