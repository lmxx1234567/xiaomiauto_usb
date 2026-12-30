"""P1 fixture-only controlled overlap; no hardware, no external NAS."""
import contextlib
import errno
import fcntl
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from bench.scan_overlap import fixture_pair
from xiaomiauto_usb.daemon import SIGNALS
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import ProcessTransport, Queue
from sim.model import encode, manifest


class TestScanOverlap(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.queue=Queue(self.root/"queue")
        self.addCleanup(self.queue.db.close)
        self.inbox=self.root/"inbox"
        self.inbox.mkdir()
        self.nas=self.root/"nas"
        self.signals=dict.fromkeys(SIGNALS,True)
        self.old=self.event(self.root/"first","old",b"a"*1_100_000)
        old2=self.root/"second"
        shutil.copytree(self.old.parent,old2)
        self.queue.observe(self.old.parent,"one")
        self.queue.observe(old2,"two")
        self.new=self.event(self.root/"new-first","new",b"b"*900_000)
        self.queue.observe(self.new.parent,"three")
        self.publish(1,self.new.parent)

    def event(self,view,name,payload):
        folder=view/name
        folder.mkdir(parents=True)
        (folder/"front.mp4").write_bytes(payload)
        (folder/"manifest.json").write_bytes(encode(manifest(name,{"front.mp4":payload})))
        return folder

    def publish(self,seq,source):
        item=self.inbox/f"{seq:020}"
        shutil.copytree(source,item/"view")
        (item/"FIXTURE").touch()
        (item/"READY").touch()
        return item

    def pair(self,overlap=True,quota=100_000_000):
        return fixture_pair(self.queue,self.inbox,self.nas,
                            lambda:self.signals.copy(),profile=None,
                            quota=quota,overlap=overlap)

    def test_actual_request_completes_during_pure_scan(self):
        scanning=threading.Event()
        receipt=threading.Event()
        real_verify=verify
        real_request=ProcessTransport.request
        def source_verify(path,body=None):
            if path.parent==self.inbox/"00000000000000000001"/"view":
                scanning.set()
                if not receipt.wait(10):
                    raise AssertionError("upload blocked by pure scan")
            return real_verify(path,body)
        def request(transport,frame):
            self.assertTrue(scanning.wait(10))
            reply=real_request(transport,frame)
            self.assertFalse((self.queue.spool/"demo/new").exists())
            if json.loads(frame)["op"]=="commit":
                self.assertEqual(reply["state"],"receipt")
                receipt.set()
            return reply
        with patch("xiaomiauto_usb.queue.verify",side_effect=source_verify),patch.object(
                ProcessTransport,"request",request):
            result=self.pair()
        self.assertEqual(result["upload"]["transfer"],"verified")
        self.assertEqual(result["capture"]["staged"],1)
        self.assertEqual(self.queue.status()["pending"],1)
        self.assertEqual(self.queue.status()["verified"],1)
        self.assertEqual(verify(self.nas/"archive/demo/old"),verify(self.old))
        self.assertEqual(verify(self.queue.spool/"demo/new"),verify(self.new))
        scan=result["scan_timing"]
        upload=result["upload_timing"]
        self.assertLess(upload["receipt_commit_mono_ns"],scan["stage_commit_mono_ns"])
        self.assertGreater(scan["phases"]["bench_pure_scan"]["ns"],0)
        self.assertEqual(self.queue.status()["status"]["last_snapshot_sequence"],f"{1:020}")

    def test_stage_waits_for_network_lock_and_frame_policy_holds(self):
        request_started=threading.Event()
        applying=threading.Event()
        real_verify=verify
        real_request=ProcessTransport.request
        real_lock=Queue.locked
        requests=[]
        def source_verify(path,body=None):
            if path.parent==self.inbox/"00000000000000000001"/"view":
                self.assertTrue(request_started.wait(10))
            return real_verify(path,body)
        @contextlib.contextmanager
        def lock(q,role="other"):
            if role=="observe":
                applying.set()
            with real_lock(q,role):
                yield
        def request(transport,frame):
            op=json.loads(frame)["op"]
            requests.append(op)
            if op=="status":
                request_started.set()
                self.assertTrue(applying.wait(10))
                # Scanner is ready to apply, but existing transfer lock
                # must prevent recovery, copy, staging, or cursor commit.
                self.assertFalse((self.queue.spool/"demo/new").exists())
            reply=real_request(transport,frame)
            if op=="put":
                self.signals["quota"]=False
            return reply
        with patch("xiaomiauto_usb.queue.verify",side_effect=source_verify),patch.object(
                Queue,"locked",lock),patch.object(ProcessTransport,"request",request):
            result=self.pair()
        self.assertEqual(requests,["status","put"])
        self.assertEqual(result["upload"]["transfer"],"hold_quota")
        self.assertEqual(result["capture"]["staged"],1)
        self.assertEqual(self.queue.status()["verified"],0)
        self.assertEqual(self.queue.status()["pending"],2)
        self.assertEqual(result["upload_timing"]["counters"]["put_ack_payload_bytes"],1048576)
        self.signals["quota"]=True
        self.assertEqual(self.pair()["upload"]["transfer"],"verified")
        self.assertEqual(verify(self.nas/"archive/demo/old"),verify(self.old))

    def test_second_view_mutation_during_apply_cannot_stage(self):
        old=self.queue.spool/"demo/old"
        real_copy=shutil.copytree
        source=self.inbox/"00000000000000000001"/"view/new"
        def changed(src,dst,*args,**kwargs):
            if src==source:
                (source/"front.mp4").write_bytes(b"c"*900_000)
            return real_copy(src,dst,*args,**kwargs)
        with patch("xiaomiauto_usb.queue.shutil.copytree",side_effect=changed):
            with self.assertRaisesRegex(ValueError,"file verification failed"):
                self.pair(quota=0)
        self.assertTrue(old.exists())
        self.assertFalse((self.queue.spool/"demo/new").exists())
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
        self.assertEqual(verify(old),verify(self.old))

    def test_serial_path_still_holds_scan_lock_and_no_overlap(self):
        result=self.pair(overlap=False)
        self.assertEqual(result["capture"]["staged"],1)
        self.assertEqual(result["upload"]["transfer"],"verified")
        self.assertLessEqual(result["scan_timing"]["end_mono_ns"],
                             result["upload_timing"]["start_mono_ns"])
        self.assertNotIn("bench_pure_scan",result["scan_timing"]["phases"])

    def test_stage_policy_rechecked_after_source_read(self):
        old_verify=verify
        def pause(path,body=None):
            result=old_verify(path,body)
            if path.parent==self.inbox/"00000000000000000001"/"view":
                self.signals["recording_headroom"]=False
            return result
        with patch("xiaomiauto_usb.queue.verify",side_effect=pause):
            with self.assertRaisesRegex(RuntimeError,"cancelled before apply"):
                self.pair(quota=0)
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
        self.assertFalse((self.queue.spool/"demo/new").exists())
        self.assertEqual(self.queue.status()["verified"],0)
        self.signals["recording_headroom"]=True
        self.assertEqual(self.pair()["capture"]["staged"],1)

    def test_bad_provider_does_not_start_transfer(self):
        (self.inbox/"00000000000000000001"/"FIXTURE").unlink()
        with patch("bench.scan_overlap.local_transport",side_effect=AssertionError("unsafe transport")):
            with self.assertRaises(OSError):
                self.pair()
        self.assertEqual(self.queue.status()["usage"],[])
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])

    def test_failed_copy_does_not_acknowledge_snapshot(self):
        with patch("xiaomiauto_usb.queue.shutil.copytree",side_effect=OSError(errno.EIO,"injected stage failure")):
            with self.assertRaises(OSError):
                self.pair()
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
        self.assertFalse((self.queue.spool/"demo/new").exists())
        self.assertEqual(self.pair()["capture"]["staged"],1)
        self.assertEqual(verify(self.queue.spool/"demo/new"),verify(self.new))

    def test_single_supervisor_and_bounded_results(self):
        with (self.queue.root/".daemon.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with self.assertRaises(BlockingIOError):
                self.pair()
        item=self.inbox/"00000000000000000001"/"view"
        for i in range(257):
            (item/f"invalid{i}").touch()
        with self.assertRaisesRegex(ValueError,"bounded result"):
            self.pair(quota=0)
        self.assertNotIn("last_snapshot_sequence",self.queue.status()["status"])
        self.assertFalse((self.queue.spool/"demo/new").exists())

    def test_invalid_intervening_view_and_same_name_conflict(self):
        invalid=self.inbox/"00000000000000000001"/"view/new/front.mp4"
        invalid.write_bytes(b"changed")
        self.assertEqual(self.pair(quota=0)["capture"]["held"],1)
        self.publish(2,self.new.parent)
        self.assertEqual(self.pair(quota=0)["capture"]["held"],1)
        self.publish(3,self.new.parent)
        self.assertEqual(self.pair(quota=0)["capture"]["staged"],1)
        replacement=self.event(self.root/"replacement","new",b"c"*900_000)
        self.publish(4,replacement.parent)
        self.assertEqual(self.pair(quota=0)["capture"]["conflict"],1)
        self.assertEqual(verify(self.queue.spool/"demo/new"),verify(self.new))
