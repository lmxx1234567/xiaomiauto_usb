"""Priority staging must shorten the critical path, never the proof."""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from xiaomiauto_usb.daemon import Inbox, SIGNALS, run
from xiaomiauto_usb.manifest import hash_file, sync_dir, verify
from xiaomiauto_usb.micam import Profile, event_key, event_manifest
from xiaomiauto_usb.queue import ProcessTransport, Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.timing import TickTiming


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class TestPriorityStage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=tempfile.TemporaryDirectory()
        cls.clip=Path(cls.fixture.name)/"sample.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                        "testsrc2=size=160x120:rate=10","-t","1","-c:v","mpeg4",str(cls.clip)],
                       check=True)
        cls.profile=Profile.load("contracts/examples/micam-candidate-profile.json")

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.source=self.root/"source"
        self.inbox=self.root/"inbox"
        self.inbox.mkdir()
        self.queue=Queue(self.root/"queue")
        self.addCleanup(self.queue.db.close)
        self.events=self.source/"MiCam/SentryClips"
        self.nas=self.root/"nas"
        self.ready=False
        for name in ("a-old","b-old"):
            self.event(name)
        # Verified old events must still be revalidated from every new view.
        self.observe(1)
        self.assertEqual(self.observe(2)["staged"],2)
        for _ in range(2):
            with local_transport(self.nas) as transport:
                self.assertEqual(self.queue.transfer(transport,quota=100_000_000,allow=True),"verified")
        self.new=self.event("z-new")
        self.new_key=event_key(self.new,self.profile)
        self.assertEqual(self.observe(3)["held"],1)

    def event(self,name):
        event=self.events/name
        event.mkdir(parents=True)
        for camera in self.profile.views:
            shutil.copyfile(self.clip,event/f"2026-01-01_00-00-00_{camera}.mp4")
        (event/"loc.json").write_text('{"synthetic":true}')
        return event

    def publish(self,seq):
        item=self.inbox/f"{seq:020}"
        if not item.exists():
            shutil.copytree(self.source,item/"view")
            (item/"FIXTURE").touch()
            (item/"READY").touch()
        return item/"view"/"MiCam/SentryClips"

    def cursor(self):
        with sqlite3.connect(self.queue.root/"queue.sqlite") as db:
            row=db.execute("SELECT value FROM status WHERE key='last_snapshot_sequence'").fetchone()
            return int(row[0]) if row else None

    def pending_row(self):
        with sqlite3.connect(self.queue.root/"queue.sqlite") as db:
            return db.execute("SELECT state FROM events WHERE device=? AND event=?",
                              (self.profile.device,self.new_key)).fetchone()

    def observe(self,seq,*,priority=True,check=lambda:None):
        self.publish(seq)
        def ready():
            check()
            self.ready=True
        def done():
            self.ready=False
        try:
            with Inbox(self.queue,self.inbox,kind="fixture").next() as (view,ident):
                return self.queue.observe(view,ident,profile=self.profile,
                    _bench_before_apply=check,_scan_check=check,_scan_ready=ready,
                    _scan_done=done,_priority_stage=priority)
        finally:
            done()

    def test_new_committed_before_old_validation_but_cursor_after_all(self):
        order=[]
        def scan(folder,profile,**kwargs):
            order.append(folder.name)
            self.assertFalse(self.ready)
            self.assertEqual(self.cursor(),3)
            if folder.name!="z-new":
                self.assertEqual(self.pending_row(),("pending",))
                self.assertIn("stage_commit_mono_ns",self.queue.timing.fields)
            return event_manifest(folder,profile,**kwargs)
        self.queue.timing=TickTiming(4)
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=scan),patch(
                "xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            self.assertEqual(self.observe(4),dict(staged=1,held=0,conflict=0))
        self.assertEqual(order,["z-new","a-old","b-old"])
        self.assertEqual(hashed.call_count,15)
        self.assertEqual(self.cursor(),4)
        self.assertLess(self.queue.timing.fields["stage_commit_mono_ns"],
                        self.queue.timing.fields["cursor_commit_mono_ns"])
        body,_=event_manifest(self.new,self.profile)
        self.assertEqual(verify(self.queue.spool/"demo"/self.new_key),body)
        self.queue.timing=None
        with local_transport(self.nas) as t:
            self.assertEqual(self.queue.transfer(t,quota=100_000_000,allow=True),"verified")
        restored=self.root/"restored"
        Receiver(self.nas).restore("demo",self.new_key,restored)
        self.assertEqual(verify(restored),body)

    def test_parallel_uploader_can_finish_while_archived_scan_still_running(self):
        self.publish(4)
        receipt=threading.Event()
        real_request=ProcessTransport.request
        def scan(folder,profile,**kwargs):
            if folder.name=="a-old":
                self.assertEqual(self.cursor(),3)
                self.assertTrue(receipt.wait(10),"upload must progress during late validation")
            return event_manifest(folder,profile,**kwargs)
        def request(transport,frame):
            reply=real_request(transport,frame)
            if json.loads(frame)["op"]=="commit":
                self.assertEqual(reply["state"],"receipt")
                receipt.set()
            return reply
        signals=lambda:dict.fromkeys(SIGNALS,True)
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=scan),patch.object(
                ProcessTransport,"request",request),contextlib.redirect_stdout(io.StringIO()):
            run(self.queue,Inbox(self.queue,self.inbox,kind="fixture"),signals,
                lambda:local_transport(self.nas),profile=self.profile,quota=100_000_000,
                reserve=0,poll=.01,iterations=120,parallel=True,priority_stage=True,
                capture_signals=signals)
        self.assertEqual(self.cursor(),4)
        self.assertEqual(self.queue.status()["verified"],3)
        self.assertEqual(self.queue.status()["pending"],0)

    def test_failure_after_early_commit_replays_same_view_without_duplicate(self):
        def fail(folder,profile,**kwargs):
            if folder.name=="a-old":
                self.assertEqual(self.pending_row(),("pending",))
                raise RuntimeError("injected interrupted scan")
            return event_manifest(folder,profile,**kwargs)
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=fail):
            with self.assertRaisesRegex(RuntimeError,"interrupted scan"):
                self.observe(4)
        self.assertEqual(self.cursor(),3)
        self.assertEqual(self.pending_row(),("pending",))
        self.assertEqual(self.observe(4)["staged"],0)
        self.assertEqual(self.cursor(),4)
        self.assertEqual(self.queue.status()["pending"],1)
        self.assertEqual(self.queue.status()["verified"],2)

    def test_failed_copy_rolls_back_observation_without_cursor_skip(self):
        real=shutil.copytree
        def fail(src,dst,*args,**kwargs):
            if Path(dst).name.startswith(".incoming-"):
                Path(dst).mkdir()
                raise OSError("injected copy failure")
            return real(src,dst,*args,**kwargs)
        with patch("xiaomiauto_usb.queue.shutil.copytree",side_effect=fail):
            with self.assertRaisesRegex(OSError,"copy failure"):
                self.observe(4)
        self.assertEqual(self.cursor(),3)
        self.assertIsNone(self.pending_row())
        self.assertFalse(self.ready)
        self.assertEqual(self.observe(4)["staged"],1)
        self.assertEqual(self.cursor(),4)

    def test_durable_orphan_before_database_commit_recovers_once(self):
        final=self.queue.spool/"demo"/self.new_key
        def fail_after_rename(path):
            sync_dir(path)
            if path==final.parent and final.exists():
                raise OSError("injected interruption after durable rename")
        with patch("xiaomiauto_usb.queue.sync_dir",side_effect=fail_after_rename):
            with self.assertRaisesRegex(OSError,"durable rename"):
                self.observe(4)
        self.assertEqual(self.cursor(),3)
        self.assertIsNone(self.pending_row())
        self.assertTrue(final.exists())
        # _recover verifies the materialized spool, then the same view is
        # consumed without publishing another event.
        self.assertEqual(self.observe(4)["staged"],0)
        self.assertEqual(self.cursor(),4)
        self.assertEqual(self.queue.status()["pending"],1)
        body,_=event_manifest(self.new,self.profile)
        self.assertEqual(verify(final),body)

    def test_stale_policy_before_early_apply_does_not_stage(self):
        permitted=True
        def check():
            if not permitted:
                raise RuntimeError("capture deferred")
        def stale(folder,profile,**kwargs):
            nonlocal permitted
            result=event_manifest(folder,profile,**kwargs)
            if folder.name=="z-new":
                permitted=False
            return result
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=stale):
            with self.assertRaisesRegex(RuntimeError,"capture deferred"):
                self.observe(4,check=check)
        self.assertEqual(self.cursor(),3)
        self.assertIsNone(self.pending_row())
        self.assertEqual(self.observe(4)["staged"],1)

    def test_same_view_first_observation_replay_does_not_create_second_proof(self):
        # New candidate with no previous observation gets interrupted before
        # finishing the first view; retry of that exact view cannot stage it.
        other=self.event("zz-first")
        other_key=event_key(other,self.profile)
        def fail(folder,profile,**kwargs):
            if folder.name=="a-old":
                raise RuntimeError("injected interruption")
            return event_manifest(folder,profile,**kwargs)
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=fail):
            with self.assertRaises(RuntimeError):
                self.observe(4)
        self.assertEqual(self.cursor(),3)
        self.assertEqual(self.observe(4)["staged"],0)
        self.assertFalse((self.queue.spool/"demo"/other_key).exists())
        self.assertEqual(self.observe(5)["staged"],1)

    def test_invalid_intervening_view_breaks_proof(self):
        invalid=self.publish(4)/"z-new"
        next(invalid.glob("*.mp4")).unlink()
        self.assertEqual(self.observe(4)["held"],1)
        self.assertEqual(self.observe(5)["held"],1)
        self.assertIsNone(self.pending_row())
        self.assertEqual(self.observe(6)["staged"],1)

    def test_archived_same_size_mtime_change_still_conflicts(self):
        changed=self.publish(4)/"a-old/loc.json"
        old=changed.stat()
        changed.write_text('{"synthetic":null}')
        os.utime(changed,ns=(old.st_atime_ns,old.st_mtime_ns))
        self.assertEqual(changed.stat().st_size,old.st_size)
        self.assertEqual(changed.stat().st_mtime_ns,old.st_mtime_ns)
        with patch("xiaomiauto_usb.micam.hash_file",wraps=hash_file) as hashed:
            self.assertEqual(self.observe(4),dict(staged=1,held=0,conflict=1))
        self.assertEqual(hashed.call_count,15)
        old_key=event_key(self.events/"a-old",self.profile)
        self.assertEqual((self.nas/"archive/demo"/old_key/"loc.json").read_text(),'{"synthetic":true}')

    def test_stale_policy_during_late_scan_preserves_stage_and_replays(self):
        permitted=True
        def check():
            if not permitted:
                raise RuntimeError("capture deferred")
        def stale(folder,profile,**kwargs):
            nonlocal permitted
            result=event_manifest(folder,profile,**kwargs)
            if folder.name=="a-old":
                permitted=False
            return result
        with patch("xiaomiauto_usb.micam.event_manifest",side_effect=stale):
            with self.assertRaisesRegex(RuntimeError,"capture deferred"):
                self.observe(4,check=check)
        self.assertEqual(self.cursor(),3)
        self.assertEqual(self.pending_row(),("pending",))
        self.assertFalse(self.ready)
        self.assertEqual(self.observe(4)["staged"],0)

    def test_bounded_inventory_never_stages(self):
        for i in range(254):
            (self.events/f"invalid-{i:03}").touch()
        with self.assertRaisesRegex(ValueError,"bounded result"):
            self.observe(4)
        self.assertEqual(self.cursor(),3)
        self.assertIsNone(self.pending_row())
