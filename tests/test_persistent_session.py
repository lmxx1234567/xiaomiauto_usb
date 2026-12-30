"""Bounded SSH session reuse exercised through daemon and framed subprocesses."""
import contextlib
import io
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from xiaomiauto_usb.daemon import Inbox, SIGNALS, run
from xiaomiauto_usb.manifest import MAX_CHUNK, verify
from xiaomiauto_usb.queue import Queue, local_transport, ssh_transport
from xiaomiauto_usb.session import ReusableSession
from sim.model import encode, manifest


class TestPersistentSession(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.q = Queue(self.root/"queue")
        self.addCleanup(self.q.db.close)
        self.inbox = self.root/"inbox"
        self.inbox.mkdir()
        self.nas = self.root/"nas"
        self.signals = dict.fromkeys(SIGNALS, True)
        self.starts = []
        self.requests = []
        self.on_request = lambda op, res: None

    def stage(self, chunks=36):
        view = self.root/"view"
        event = view/"event"
        event.mkdir(parents=True)
        data = b"x"*(chunks*MAX_CHUNK)
        self.body = encode(manifest("event",{"clip.mp4":data}))
        (event/"clip.mp4").write_bytes(data)
        (event/"manifest.json").write_bytes(self.body)
        self.q.observe(view,"first")
        self.assertEqual(self.q.observe(view,"second")["staged"],1)

    @contextlib.contextmanager
    def connect(self):
        with local_transport(self.nas) as real:
            self.assertTrue(all(p.poll() is not None for p in self.starts))
            self.starts.append(real.process)
            session_id = len(self.starts)
            class Count:
                def request(_, frame):
                    op = json.loads(frame)["op"]
                    res = real.request(frame)
                    self.requests.append((session_id,op,res))
                    self.on_request(op,res)
                    return res
            yield Count()

    def run_daemon(self, count, signs=None):
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            run(self.q,Inbox(self.q,self.inbox,kind="fixture"),
                signs or (lambda:self.signals),self.connect,
                profile=None,quota=100000000,reserve=0,poll=.001,
                iterations=count,reuse_ssh=True)
        self.assertTrue(all(p.poll() is not None for p in self.starts))
        return [json.loads(line)["transfer"] for line in log.getvalue().splitlines()]

    def test_adjacent_partial_ticks_reuse_one_process_and_reconcile_status(self):
        self.stage()
        self.assertEqual(self.run_daemon(4),["partial","partial","verified","idle"])
        self.assertEqual(len(self.starts),1)
        self.assertEqual(sum(op=="status" for _,op,_ in self.requests),3)
        self.assertEqual(self.q.status()["pending"],0)
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_empty_queue_or_policy_hold_opens_no_process(self):
        self.assertEqual(self.run_daemon(1),["idle"])
        self.stage()
        self.signals["hotspot"]=False
        self.assertEqual(self.run_daemon(1),["hold_hotspot"])
        self.assertEqual(self.starts,[])

    def test_hold_after_put_closes_before_resume_and_reconciles(self):
        self.stage(17)
        def first(op,res):
            if op=="put" and len(self.starts)==1:
                self.signals["hotspot"]=False
        self.on_request=first
        def resume():
            if len(self.starts)==1 and self.starts[-1].poll() is not None:
                self.signals["hotspot"]=True
            return self.signals
        self.assertEqual(self.run_daemon(2,resume),["hold_hotspot","verified"])
        self.assertEqual(len(self.starts),2)
        self.assertEqual([(sid,reply["offsets"]["clip.mp4"]) for sid,op,reply in self.requests
                          if op=="status"],[(1,0),(2,MAX_CHUNK)])
        self.assertEqual(self.q.status()["usage"][0]["payload_attempted"],17*MAX_CHUNK)
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_transport_error_lost_ack_reopens_and_uses_receiver_offset(self):
        self.stage(17)
        def fail(op,res):
            if op=="put" and len(self.starts)==1:
                raise EOFError("lost response")
        self.on_request=fail
        self.assertEqual(self.run_daemon(2),["transport_error","verified"])
        self.assertEqual(len(self.starts),2)
        self.assertEqual([(sid,reply["offsets"]["clip.mp4"]) for sid,op,reply in self.requests
                          if op=="status"],[(1,0),(2,MAX_CHUNK)])
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_new_snapshot_closes_session_before_scan_and_resume(self):
        self.stage(17)
        def publish(op,res):
            if op=="put" and len(self.starts)==1 and res["offset"]==16*MAX_CHUNK:
                item=self.inbox/f"{1:020}"
                shutil.copytree(self.root/"view",item/"view")
                (item/"FIXTURE").touch()
                (item/"READY").touch()
        self.on_request=publish
        self.assertEqual(self.run_daemon(2),["partial","verified"])
        self.assertEqual(len(self.starts),2)
        self.assertEqual(self.q.status()["status"]["last_snapshot_sequence"],f"{1:020}")
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_hold_on_last_frame_of_partial_tick_closes_before_next_work(self):
        self.stage(17)
        def hold(op,res):
            if op=="put" and len(self.starts)==1 and res["offset"]==16*MAX_CHUNK:
                self.signals["thermal_headroom"]=False
        self.on_request=hold
        self.assertEqual(self.run_daemon(2),["partial","hold_thermal_headroom"])
        self.assertEqual(len(self.starts),1)
        self.signals["thermal_headroom"]=True
        self.assertEqual(self.run_daemon(1),["verified"])
        self.assertEqual(len(self.starts),2)
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_partial_iteration_shutdown_closes_process_and_pending_persists(self):
        self.stage()
        self.assertEqual(self.run_daemon(1),["partial"])
        self.assertEqual(self.q.status()["pending"],1)
        self.assertEqual(len(self.starts),1)
        self.assertEqual(self.run_daemon(2),["partial","verified"])
        self.assertEqual(len(self.starts),2)
        self.assertEqual(verify(self.nas/"archive/demo/event"),self.body)

    def test_age_cap_and_idle_expiry_without_network(self):
        closed = threading.Event()
        calls = []
        now = [0.]
        @contextlib.contextmanager
        def fake():
            calls.append(1)
            try:
                class T:
                    def request(self,frame): return frame
                yield T()
            finally:
                closed.set()
        s=ReusableSession(fake,max_age=2,max_idle=.1,clock=lambda:now[0])
        try:
            with s() as t:
                self.assertEqual(t.request(b"x"),b"x")
            self.assertTrue(closed.wait(3),"idle timer must close without another tick")
            closed.clear()
            with s() as t:
                now[0]=2.1
                with self.assertRaises(EOFError):
                    t.request(b"not sent")
            self.assertTrue(closed.is_set())
            self.assertEqual(len(calls),2)
        finally:
            s.close()

    def test_ssh_pinning_options_unchanged_no_multiplexing(self):
        with patch("xiaomiauto_usb.queue.ProcessTransport") as factory:
            ssh_transport("127.0.0.1","/pin","/identity","backup",2222)
        argv=factory.call_args.args[0]
        for option in ("StrictHostKeyChecking=yes","UserKnownHostsFile=/pin",
                       "GlobalKnownHostsFile=/dev/null","IdentityAgent=none",
                       "ClearAllForwardings=yes","ControlMaster=no",
                       "ControlPath=none","ControlPersist=no"):
            self.assertIn(option,argv)
        self.assertIn("/identity",argv)
        self.assertEqual(argv[-1],"127.0.0.1")

    def test_cli_sigterm_reaps_borrowed_child(self):
        self.stage()
        # A disposable fake 'ssh' process exercises *actual* daemon CLI and its
        # signal handler without connecting anywhere. Real SSH pinning is tested
        # independently by the hosted loopback integration.
        bindir=self.root/"bin"
        bindir.mkdir()
        pidfile=self.root/"child.pid"
        program=bindir/"ssh"
        program.write_text("#!"+sys.executable+"\n"
                           "import os,sys,time\n"
                           "from pathlib import Path\n"
                           "from xiaomiauto_usb.receiver import serve\n"
                           "Path(os.environ['TEST_PID']).write_text(str(os.getpid()))\n"
                           "class Slow:\n"
                           " def readline(self,n):\n"
                           "  time.sleep(.02)\n"
                           "  return sys.stdin.buffer.readline(n)\n"
                           "serve(os.environ['TEST_NAS'],Slow(),sys.stdout.buffer)\n")
        program.chmod(0o700)
        signals=self.root/"signals.json"
        signals.write_text(json.dumps(self.signals|{"observed_at_unix":time.time()}))
        repo=Path(__file__).resolve().parents[1]
        env=os.environ|{"PATH":str(bindir)+os.pathsep+os.environ["PATH"],
                         "TEST_PID":str(pidfile),"TEST_NAS":str(self.nas),
                         "PYTHONPATH":str(repo)}
        args=[sys.executable,"-P","-m","xiaomiauto_usb.daemon",
              "--queue",str(self.q.root),"--inbox",str(self.inbox),
              "--snapshot-kind","fixture","--signals",str(signals),
              "--candidate-profile",str(repo/"contracts/examples/micam-candidate-profile.json"),
              "--ssh","localhost","--known-hosts","unused","--identity","unused",
              "--quota","100000000","--reserve","0","--max-age","60"]
        p=subprocess.Popen(args,env=env,cwd=self.root,stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE,text=True)
        try:
            self.assertTrue(select.select([p.stdout],[],[],20)[0])
            self.assertEqual(json.loads(p.stdout.readline())["transfer"],"partial")
            child=int(pidfile.read_text())
            p.send_signal(signal.SIGTERM)
            out,err=p.communicate(timeout=10)
            self.assertEqual(p.returncode,0,err)
            with self.assertRaises(ProcessLookupError):
                os.kill(child,0)
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate(timeout=10)
