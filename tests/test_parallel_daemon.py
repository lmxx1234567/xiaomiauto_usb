"""Continuous daemon P1: independent immutable scans and durable uploads."""
import contextlib
import io
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from xiaomiauto_usb.daemon import Inbox, SIGNALS, run
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import ProcessTransport, Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.timing import TimingLog
from sim.model import encode, manifest


class TestParallelDaemon(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.queue=Queue(self.root/"queue")
        self.addCleanup(self.queue.db.close)
        self.inbox=self.root/"inbox"
        self.inbox.mkdir()
        self.nas=self.root/"nas"
        self.signals=dict.fromkeys(SIGNALS,True)
        self.old=self.event("old",b"a"*1_100_000)
        self.queue.observe(self.old.parent,"old1")
        self.queue.observe(self.old.parent,"old2")
        self.new=self.event("new",b"b"*900_000)
        self.publish(1,self.new.parent)
        self.publish(2,self.new.parent)

    def event(self,name,data):
        folder=self.root/("source-"+name)/name
        folder.mkdir(parents=True)
        (folder/"front.mp4").write_bytes(data)
        (folder/"manifest.json").write_bytes(encode(manifest(name,{"front.mp4":data})))
        return folder

    def publish(self,seq,source):
        item=self.inbox/f"{seq:020}"
        shutil.copytree(source,item/"view")
        (item/"FIXTURE").touch()
        (item/"READY").touch()
        return item

    def exercise(self,iterations=80,log=None,quota=100_000_000):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            run(self.queue,Inbox(self.queue,self.inbox,kind="fixture"),
                lambda:self.signals.copy(),lambda:local_transport(self.nas,large_chunks=True),
                profile=None,quota=quota,reserve=0,poll=.01,iterations=iterations,
                parallel=True,capture_signals=lambda:self.signals.copy(),
                large_chunks=True,timing_log=log)
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_scans_and_uploads_continue_and_restore(self):
        scanning=threading.Event()
        receipt=threading.Event()
        real_request=ProcessTransport.request
        def source_verify(path,body=None):
            if path.parent==self.inbox/"00000000000000000001"/"view":
                scanning.set()
                self.assertTrue(receipt.wait(5),"upload must progress during immutable scan")
            return verify(path,body)
        def request(transport,frame):
            self.assertTrue(scanning.wait(5))
            reply=real_request(transport,frame)
            if json.loads(frame)["op"]=="commit":
                receipt.set()
            return reply
        with patch("xiaomiauto_usb.queue.verify",side_effect=source_verify),patch.object(ProcessTransport,"request",request):
            self.exercise()
        status=self.queue.status()
        self.assertEqual(status["verified"],2)
        self.assertEqual(status["pending"],0)
        self.assertEqual(status["status"]["last_snapshot_sequence"],f"{2:020}")
        for event,source in (("old",self.old),("new",self.new)):
            restore=self.root/("restore-"+event)
            Receiver(self.nas).restore("demo",event,restore)
            self.assertEqual(verify(restore),verify(source))

    def test_priority_does_not_start_next_frame_before_stage(self):
        request_started=threading.Event()
        applying=threading.Event()
        real_request=ProcessTransport.request
        real_lock=Queue.locked
        ops=[]
        def source_verify(path,body=None):
            if path.parent==self.inbox/"00000000000000000001"/"view":
                self.assertTrue(request_started.wait(5))
            return verify(path,body)
        @contextlib.contextmanager
        def lock(queue,role="other"):
            if role=="observe":
                applying.set()
            with real_lock(queue,role):
                yield
        def request(transport,frame):
            op=json.loads(frame)["op"]
            ops.append(op)
            if len(ops)==1:
                self.assertEqual(op,"status")
                request_started.set()
                self.assertTrue(applying.wait(5))
            elif len(ops)==2:
                self.assertEqual(op,"status","must recheck status after priority hold")
            return real_request(transport,frame)
        with patch("xiaomiauto_usb.queue.verify",side_effect=source_verify),patch.object(Queue,"locked",lock),patch.object(ProcessTransport,"request",request):
            self.exercise()
        self.assertEqual(self.queue.status()["verified"],2)

    def test_capture_hold_does_not_advance_cursor_and_restarts(self):
        def changed(path,body=None):
            if path.parent==self.inbox/"00000000000000000001"/"view":
                self.signals["recording_headroom"]=False
            return verify(path,body)
        with patch("xiaomiauto_usb.queue.verify",side_effect=changed):
            self.exercise(iterations=5,quota=0)
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
        self.assertFalse((self.queue.spool/"demo/new").exists())
        self.signals["recording_headroom"]=True
        self.exercise()
        self.assertEqual(self.queue.status()["verified"],2)

    def test_stage_failure_stops_and_preserves_cursor(self):
        real_copy=shutil.copytree
        def fail(src,dst,*args,**kwargs):
            if src==self.inbox/"00000000000000000002"/"view/new":
                raise OSError("injected stage failure")
            return real_copy(src,dst,*args,**kwargs)
        with patch("xiaomiauto_usb.queue.shutil.copytree",side_effect=fail):
            with self.assertRaisesRegex(RuntimeError,"parallel scanner failed"):
                self.exercise()
        self.assertEqual(self.queue.status()["status"]["last_snapshot_sequence"],f"{1:020}")
        self.exercise()
        self.assertEqual(self.queue.status()["verified"],2)

    def test_unavailable_provider_never_transmits(self):
        (self.inbox/"00000000000000000001"/"FIXTURE").unlink()
        with patch.object(ProcessTransport,"request",side_effect=AssertionError("unsafe request")):
            self.exercise(iterations=5)
        self.assertEqual(self.queue.status()["usage"],[])
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])

    def test_two_role_timing_is_complete_json_and_bounded(self):
        path=self.root/"timing.jsonl"
        log=TimingLog(path)
        try:
            self.exercise(log=log)
        finally:
            log.close()
        rows=[json.loads(x) for x in path.read_text().splitlines()]
        self.assertEqual({r["role"] for r in rows},{"scanner","uploader"})
        self.assertEqual(sum(r["counters"].get("verified_receipt_payload_bytes",0) for r in rows),2_000_000)
        self.assertEqual(sum(r["counters"].get("staged_payload_bytes",0) for r in rows),900_000)
