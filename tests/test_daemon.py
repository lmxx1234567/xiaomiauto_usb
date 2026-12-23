"""Service provider contracts and fail-closed restart behavior."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from mvp.daemon import Inbox, SIGNALS, SignalFile
from mvp.queue import Queue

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
        if ready: (folder/"READY").touch()
        return folder

    def test_sequence_restart_and_failed_processing(self):
        first=self.publish(1)
        second=self.publish(2)
        with Inbox(self.queue,self.inbox).next() as snap:
            self.assertEqual(snap,(first/"view",first.name))
        # A failed processing context must not acknowledge the view.
        with self.assertRaises(RuntimeError):
            with Inbox(self.queue,self.inbox).next() as snap:
                self.assertEqual(snap,(second/"view",second.name))
                raise RuntimeError()
        with Inbox(self.queue,self.inbox).next() as snap:
            self.assertEqual(snap,(second/"view",second.name))
        with Inbox(self.queue,self.inbox).next() as snap:
            self.assertIsNone(snap)

    def test_not_ready_lower_sequence(self):
        first=self.publish(1,False)
        self.publish(2)
        with Inbox(self.queue,self.inbox).next() as snap:
            self.assertIsNone(snap)
        (first/"READY").touch()
        with Inbox(self.queue,self.inbox).next() as snap:
            self.assertEqual(snap[1],first.name)
