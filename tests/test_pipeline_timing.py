"""Optional timing diagnostics must not change daemon safety or default JSON."""
import contextlib
import errno
import fcntl
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from xiaomiauto_usb.daemon import Inbox, SIGNALS, run
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.micam import Profile
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.timing import TickTiming, TimingLog


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg required for timing media fixtures")
class TestPipelineTiming(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.repo=Path(__file__).resolve().parents[1]
        self.profile_path=self.repo/"contracts/examples/micam-candidate-profile.json"
        self.profile=Profile.load(self.profile_path)
        view=self.root/"source"
        event=view/"MiCam/SentryClips/test-private-event-name"
        event.mkdir(parents=True)
        clip=self.root/"sample.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                        "color=c=black:s=160x120:r=10","-t","1","-c:v","mpeg4",str(clip)],
                       check=True)
        for camera in self.profile.views:
            shutil.copyfile(clip,event/f"2026-01-01_00-00-00_{camera}.mp4")
        self.payload=sum(p.stat().st_size for p in event.iterdir())
        self.view=view

    def lab(self, name):
        root=self.root/name
        inbox=root/"inbox"
        inbox.mkdir(parents=True)
        for i in (1,2):
            snap=inbox/f"{i:020}"
            shutil.copytree(self.view,snap/"view")
            (snap/"FIXTURE").touch()
            (snap/"READY").touch()
        sig=root/"signals.json"
        sig.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time()}))
        return root,inbox,sig

    def cli(self, name, *, timed, parallel=False, priority=False, proofs=False):
        root,inbox,sig=self.lab(name)
        args=[sys.executable,"-P","-m","xiaomiauto_usb.daemon","--queue",str(root/"queue"),
              "--inbox",str(inbox),"--snapshot-kind","fixture","--signals",str(sig),
              "--candidate-profile",str(self.profile_path),"--local",str(root/"nas"),
              "--quota","10000000","--reserve","0","--poll",".001","--iterations","2"]
        path=root/"timing.jsonl"
        if timed: args+=["--timing-log",str(path)]
        if proofs:
            key=root/"proof.key"
            key.write_bytes(os.urandom(32))
            key.chmod(0o600)
            args+=["--proof-key-file",str(key)]
        if parallel: args+=["--parallel","--poll",".02","--iterations","120"]
        if priority: args+=["--priority-stage"]
        p=subprocess.run(args,cwd=self.root,env=os.environ|{"PYTHONPATH":str(self.repo)},
                         capture_output=True,text=True,check=True,timeout=30)
        q=Queue(root/"queue")
        try:
            self.assertEqual(q.status()["verified"],1)
            usage=q.status()["usage"][0]
        finally:q.db.close()
        archived=next((root/"nas/archive/demo").iterdir())
        return p.stdout,p.stderr,path,usage,verify(archived)

    def test_actual_cli_opt_in_and_default_equivalence(self):
        old,err,absent,u,body=self.cli("default",timed=False)
        new,err2,path,u2,body2=self.cli("timed",timed=True)
        self.assertEqual(old,new)
        self.assertEqual(err,err2)
        self.assertEqual(body,body2)
        self.assertEqual(u,u2)
        self.assertFalse(absent.exists())
        self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
        text=path.read_text()
        self.assertNotIn("test-private-event-name",text)
        self.assertNotIn(str(self.root),text)
        self.assertNotIn("2026-01-01_00-00-00_",text)
        first,second=[json.loads(line) for line in text.splitlines()]
        self.assertEqual([first["transfer"],second["transfer"]],["idle","verified"])
        self.assertEqual([first["snapshot_sequence"],second["snapshot_sequence"]],
                         [f"{1:020}",f"{2:020}"])
        self.assertNotIn("stage_commit_mono_ns",first)
        self.assertNotIn("event_proofs",first)
        self.assertNotIn("event_proofs",second)
        self.assertEqual(second["counters"]["source_hash_bytes"],self.payload)
        self.assertEqual(second["counters"]["staged_payload_bytes"],self.payload)
        self.assertEqual(second["counters"]["charged_payload_bytes"],self.payload)
        self.assertEqual(second["counters"]["put_ack_payload_bytes"],self.payload)
        self.assertEqual(second["counters"]["verified_receipt_payload_bytes"],self.payload)
        self.assertEqual(second["counters"]["charged_reserved_bytes"],u2["reserved_bytes"])
        self.assertEqual(second["counters"]["charged_frame_bytes"],u2["framed_request_bytes"])
        self.assertEqual(second["phases"]["media_probe"]["count"],4)
        self.assertEqual(second["phases"]["candidate_hash"]["count"],4)
        for key in ("observe_lock_wait","observe_lock_held","pending_lock_wait",
                    "transfer_lock_wait","view_acquire","stage_copy","stage_spool_verify",
                    "stage_file_fsync","stage_dir_fsync","stage_rename_parent_sync",
                    "observe_commit","cursor_commit","upload_window","receipt_commit",
                    "request_status","request_put","request_commit","payload_encode","spool_read"):
            self.assertGreater(second["phases"][key]["count"],0,key)
            self.assertGreaterEqual(second["phases"][key]["ns"],0,key)
        self.assertEqual(second["phases"]["request"]["count"],second["phases"]["precharge_commit"]["count"])
        self.assertLessEqual(second["start_mono_ns"],second["stage_commit_mono_ns"])
        self.assertLessEqual(second["stage_commit_mono_ns"],second["cursor_commit_mono_ns"])
        self.assertLessEqual(second["cursor_commit_mono_ns"],second["receipt_commit_mono_ns"])
        self.assertLessEqual(second["receipt_commit_mono_ns"],second["end_mono_ns"])

    def test_parallel_actual_cli_and_timing_roles(self):
        output,err,path,usage,body=self.cli("parallel",timed=True,parallel=True,proofs=True)
        self.assertEqual(err,"")
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual({row["role"] for row in rows},{"scanner","uploader"})
        self.assertEqual(sum(row["counters"].get("staged_payload_bytes",0) for row in rows),self.payload)
        self.assertEqual(sum(row["counters"].get("verified_receipt_payload_bytes",0) for row in rows),self.payload)
        self.assertEqual({json.loads(line)["role"] for line in output.splitlines()},{"scanner","uploader"})
        # Scheduling may add a valid STATUS request when capture preempts a
        # transfer; compare each actual trace with its own durable ledger,
        # not the request count from a different parallel run.
        for counter,field in (("charged_payload_bytes","payload_attempted"),
                              ("charged_frame_bytes","framed_request_bytes"),
                              ("charged_reserved_bytes","reserved_bytes")):
            self.assertEqual(sum(row["counters"].get(counter,0) for row in rows),usage[field])
        proofs=sorted((p for row in rows for p in row.get("event_proofs",[])),
                      key=lambda p:p["mono_ns"])
        self.assertEqual([p["kind"] for p in proofs],["observed","staged","verified"])
        token=hmac.digest((path.parent/"proof.key").read_bytes(),hashlib.sha256(body).digest(),"sha256").hex()
        self.assertEqual({p["token"] for p in proofs},{token})

    def test_priority_stage_actual_cli(self):
        output,err,path,usage,body=self.cli("priority",timed=True,parallel=True,priority=True)
        self.assertEqual(err,"")
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        committed=[row for row in rows if "first_stage_commit_mono_ns" in row]
        self.assertEqual(len(committed),1)
        self.assertLessEqual(committed[0]["first_stage_commit_mono_ns"],
                             committed[0]["stage_commit_mono_ns"])
        self.assertLess(committed[0]["stage_commit_mono_ns"],
                        committed[0]["cursor_commit_mono_ns"])
        self.assertEqual(sum(row["counters"].get("verified_receipt_payload_bytes",0)
                             for row in rows),self.payload)

    def test_private_event_proofs_join_independent_restore(self):
        _,_,_,usage0,manifest0=self.cli("baseline-proof",timed=True)
        _,_,path,usage,manifest=self.cli("event-proof",timed=True,proofs=True)
        self.assertEqual(usage0,usage)
        self.assertEqual(manifest0,manifest)
        key=(path.parent/"proof.key").read_bytes()
        body_hash=hashlib.sha256(manifest).digest()
        token=hmac.digest(key,body_hash,"sha256").hex()
        raw=path.read_text()
        self.assertNotIn(body_hash.hex(),raw)
        self.assertNotIn(key.hex(),raw)
        self.assertNotIn("test-private-event-name",raw)
        self.assertNotIn(str(self.root),raw)
        proofs=sorted((p for line in raw.splitlines() for p in json.loads(line).get("event_proofs",[])),
                      key=lambda p:p["mono_ns"])
        self.assertEqual([p["kind"] for p in proofs],["observed","staged","verified"])
        self.assertEqual({p["token"] for p in proofs},{token})
        self.assertEqual({p["payload_bytes"] for p in proofs},{self.payload})
        self.assertEqual(len({p["mono_ns"] for p in proofs}),3)
        _,_,other,_,_=self.cli("event-proof2",timed=True,proofs=True)
        self.assertNotIn(token,other.read_text())

    def test_write_failure_disables_only_metrics_not_queue(self):
        root,inbox,sig=self.lab("write-fault")
        q=Queue(root/"queue")
        self.addCleanup(q.db.close)
        log=TimingLog(root/"timing.jsonl")
        self.addCleanup(log.close)
        fd=log.fd
        real=os.write
        def fail_only_log(target,data):
            if target==fd and log.fd is not None:
                raise OSError(errno.ENOSPC,"private path must not leak")
            return real(target,data)
        out,err=io.StringIO(),io.StringIO()
        with patch("xiaomiauto_usb.timing.os.write",side_effect=fail_only_log),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            run(q,Inbox(q,inbox,kind="fixture"),lambda:dict.fromkeys(SIGNALS,True),
                lambda:local_transport(root/"nas"),profile=self.profile,quota=10000000,
                reserve=0,poll=.001,iterations=2,timing_log=log)
        self.assertEqual([json.loads(l)["transfer"] for l in out.getvalue().splitlines()],["idle","verified"])
        self.assertEqual(q.status()["verified"],1)
        self.assertIsNone(log.fd)
        self.assertIn("timing log disabled",err.getvalue())
        self.assertNotIn("private path",err.getvalue())

    def test_failed_stage_never_gets_post_commit_stamp(self):
        root,inbox,sig=self.lab("stage-fault")
        q=Queue(root/"queue")
        self.addCleanup(q.db.close)
        key=root/"proof.key"
        key.write_bytes(os.urandom(32))
        key.chmod(0o600)
        log=TimingLog(root/"timing.jsonl",proof_key_file=key)
        self.addCleanup(log.close)
        with patch("xiaomiauto_usb.queue.shutil.copytree",side_effect=OSError(errno.EIO,"injected copy failure")),contextlib.redirect_stdout(io.StringIO()):
            run(q,Inbox(q,inbox,kind="fixture"),lambda:dict.fromkeys(SIGNALS,True),
                lambda:self.fail("must not upload unstaged candidate"),profile=self.profile,
                quota=10000000,reserve=0,poll=.001,iterations=2,timing_log=log)
        first,failed=[json.loads(l) for l in (root/"timing.jsonl").read_text().splitlines()]
        self.assertEqual(failed["transfer"],"adapter_error")
        self.assertIn("stage_copy",failed["phases"])
        self.assertNotIn("stage_commit_mono_ns",failed)
        self.assertNotIn("cursor_commit_mono_ns",failed)
        self.assertNotIn("staged_payload_bytes",failed["counters"])
        self.assertEqual([p["kind"] for p in first["event_proofs"]],["observed"])
        self.assertNotIn("event_proofs",failed)
        self.assertEqual(q.status()["pending"],0)
        self.assertEqual(q.status()["status"]["last_snapshot_sequence"],f"{1:020}")


class TestTimingBoundaries(unittest.TestCase):
    def test_proof_key_validation_and_record_bound(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            key=root/"key"
            key.write_bytes(os.urandom(32))
            key.chmod(0o644)
            with self.assertRaises(ValueError):
                TimingLog(root/"log",proof_key_file=key)
            key.chmod(0o600)
            (root/"link").symlink_to(key)
            with self.assertRaises(OSError):
                TimingLog(root/"log",proof_key_file=root/"link")
            with self.assertRaises(ValueError):
                TimingLog(root/"log",proof_key_file=key,excluded=(key,))
            log=TimingLog(root/"log",proof_key_file=key)
            try:
                tick=log.begin(1)
                for _ in range(300):
                    tick.event("staged","00"*32,123)
                self.assertEqual(len(tick.fields["event_proofs"]),256)
                self.assertEqual(tick.counters["event_proofs_dropped"],44)
            finally:log.close()
    def test_new_file_excluded_paths_cap_and_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            queue=root/"queue"
            queue.mkdir()
            with self.assertRaises(ValueError):
                TimingLog(queue/"timing",excluded=(queue,))
            existing=root/"existing"
            existing.write_text("preserve")
            with self.assertRaises(FileExistsError):
                TimingLog(existing)
            link=root/"link"
            link.symlink_to(existing)
            with self.assertRaises(FileExistsError):
                TimingLog(link)
            self.assertEqual(existing.read_text(),"preserve")
            path=root/"log"
            log=TimingLog(path,max_bytes=2048)
            try:
                log.finish(log.begin(1),{"transfer":"private/remote/string","capture":None})
                row=json.loads(path.read_text())
                self.assertEqual(row["transfer"],"other")
                self.assertNotIn("private",path.read_text())
            finally:log.close()
            log=TimingLog(root/"tiny",max_bytes=1)
            with contextlib.redirect_stderr(io.StringIO()):
                log.finish(log.begin(1),{"transfer":"idle","capture":None})
            self.assertIsNone(log.fd)
            self.assertEqual((root/"tiny").stat().st_size,0)

    def test_measures_real_queue_lock_wait(self):
        with tempfile.TemporaryDirectory() as d:
            q=Queue(Path(d)/"queue")
            q.timing=TickTiming(1)
            ready=threading.Event()
            def block():
                with (q.root/".lock").open("a") as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX)
                    ready.set()
                    time.sleep(.08)
            t=threading.Thread(target=block)
            t.start()
            try:
                self.assertTrue(ready.wait(2))
                with q.locked("observe"):
                    pass
                self.assertGreater(q.timing.phases["observe_lock_wait"]["ns"],20_000_000)
                self.assertEqual(q.timing.phases["observe_lock_wait"]["count"],1)
                self.assertEqual(q.timing.phases["observe_lock_held"]["count"],1)
            finally:
                t.join()
                q.db.close()
