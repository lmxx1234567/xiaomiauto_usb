"""M0 regression of actual filesystem, SQLite and receiver subprocesses."""
import base64
import json
import shutil
import tempfile
import threading
from contextlib import nullcontext
import unittest
from pathlib import Path

from xiaomiauto_usb.manifest import digest, parse, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.policy import decide
from xiaomiauto_usb.worker import iteration
from xiaomiauto_usb.loopback import Server, Transport
from xiaomiauto_usb.receiver import Receiver
from sim.model import encode, manifest

class TestArchive(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.queue = self.root/"queue"
        self.nas = self.root/"nas"
        self.view = self.root/"view"
        self.view.mkdir()
        self.event = self.view/"sample"
        self.event.mkdir()
        self.clips = {"front.mp4": b"a"*400000,"rear.mp4":b"b"*370000}
        self.body = encode(manifest("sample", self.clips))

    def tearDown(self):
        self.temp.cleanup()

    def seal(self):
        for name,data in self.clips.items():
            (self.event/name).write_bytes(data)
        (self.event/"manifest.json").write_bytes(self.body)

    def stage(self):
        self.seal()
        q = Queue(self.queue)
        self.assertEqual(q.observe(self.view,"first")["staged"],0)
        self.assertEqual(q.observe(self.view,"first")["staged"],0)
        self.assertEqual(q.observe(self.view,"second")["staged"],1)
        return q

    def transfer(self, **kwargs):
        with local_transport(self.nas) as transport:
            opts = dict(quota=10000000,allow=True)
            opts.update(kwargs)
            return Queue(self.queue).transfer(transport,**opts)

    def test_policy_unknown_and_recording_priority(self):
        self.assertEqual(decide({},100).bytes,0)
        signals = dict.fromkeys(("power","snapshot_safe","recording_headroom","thermal_headroom",
                                 "hotspot","internet","nas","quota"),True)
        self.assertEqual(decide(signals,100).bytes,100)
        signals["recording_headroom"] = False
        self.assertEqual(decide(signals,100).reason,"hold_recording_headroom")

    def test_outage_resume_restore_without_source(self):
        q = self.stage()
        self.assertEqual(q.transfer(None,quota=10000000),"policy_unknown")
        shutil.rmtree(self.view)
        self.assertEqual(self.transfer(max_chunks=1),"partial")
        self.assertEqual(Queue(self.queue).status()["pending"],1)
        self.assertEqual(self.transfer(),"verified")
        self.assertEqual(self.transfer(),"idle")
        restored=self.root/"restore"
        self.assertEqual(Receiver(self.nas).restore("demo","sample",restored),digest(self.body))
        self.assertEqual(verify(restored),self.body)
        for name,data in self.clips.items():
            self.assertEqual((restored/name).read_bytes(),data)

    def test_payload_limit_across_files_and_exact_commit(self):
        self.clips = {"front.mp4":b"a"*200,"rear.mp4":b"b"*200}
        self.body = encode(manifest("sample",self.clips))
        self.stage()
        self.assertEqual(self.transfer(payload_limit=250),"partial")
        part = self.nas/"staging"/"demo"/"sample"
        self.assertEqual((part/"front.mp4").stat().st_size,200)
        self.assertEqual((part/"rear.mp4").stat().st_size,50)
        self.assertEqual(self.transfer(payload_limit=150),"verified")
        for invalid in (0,-1,True,1.5):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.transfer(payload_limit=invalid)

    def test_lost_receipt_reconcile(self):
        self.stage()
        class LostCommit:
            def __init__(self, real):
                self.real=real
            def request(self, frame):
                reply=self.real.request(frame)
                if json.loads(frame)["op"]=="commit":
                    raise EOFError()
                return reply
        with local_transport(self.nas) as t:
            self.assertEqual(Queue(self.queue).transfer(LostCommit(t),quota=10000000,allow=True),"transport_error")
        self.assertEqual(Queue(self.queue).status()["pending"],1)
        self.assertEqual(self.transfer(),"verified")
        self.assertEqual(len(list((self.nas/"archive"/"demo").iterdir())),1)

    def test_tcp_drop_resume_and_restore(self):
        self.stage()
        with Server(self.nas) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                class DropAfterPut:
                    def __init__(self,t): self.t=t
                    def request(self,frame):
                        reply=self.t.request(frame)
                        if json.loads(frame)["op"]=="put":
                            self.t.sock.shutdown(2)
                            raise EOFError()
                        return reply
                with Transport(server.server_address[1]) as client:
                    self.assertEqual(Queue(self.queue).transfer(DropAfterPut(client),allow=True,quota=10000000),"transport_error")
                with Transport(server.server_address[1]) as client:
                    self.assertEqual(Queue(self.queue).transfer(client,allow=True,quota=10000000),"verified")
            finally:
                server.shutdown()
                thread.join(timeout=5)
        self.assertEqual(verify(self.nas/"archive"/"demo"/"sample"),self.body)

    def test_worker_offline_stage_and_recording_priority(self):
        self.seal()
        q=Queue(self.queue)
        signals=dict.fromkeys(("power","snapshot_safe","recording_headroom","thermal_headroom",
                               "hotspot","internet","nas","quota"),True)
        def forbidden(): self.fail("unexpected work while held")
        signals["recording_headroom"]=False
        self.assertEqual(iteration(q,lambda:signals,forbidden,forbidden,quota=10000000,reserve=0)["transfer"],"hold_recording_headroom")
        signals["recording_headroom"]=True
        signals["hotspot"]=False
        self.assertEqual(iteration(q,lambda:signals,lambda:nullcontext((self.view,"a")),forbidden,quota=10000000,reserve=0)["capture"]["held"],1)
        self.assertEqual(iteration(q,lambda:signals,lambda:nullcontext((self.view,"b")),forbidden,quota=10000000,reserve=0)["capture"]["staged"],1)
        signals["hotspot"]=True
        self.assertEqual(iteration(q,lambda:signals,lambda:nullcontext(None),lambda:local_transport(self.nas),quota=10000000,reserve=0,max_chunks=16)["transfer"],"verified")

    def test_actual_receiver_process_kill(self):
        self.stage()
        class KillAfterPut:
            def __init__(self,t): self.t=t
            def request(self,frame):
                result=self.t.request(frame)
                if json.loads(frame)["op"]=="put":
                    self.t.process.kill()
                    self.t.process.wait()
                    raise EOFError()
                return result
        with local_transport(self.nas) as t:
            self.assertEqual(Queue(self.queue).transfer(KillAfterPut(t),allow=True,quota=10000000),"transport_error")
        self.assertEqual(Queue(self.queue).status()["pending"],1)
        self.assertEqual(self.transfer(),"verified")

    def test_recording_reserve(self):
        self.seal()
        q=Queue(self.queue)
        q.observe(self.view,"one")
        self.assertEqual(q.observe(self.view,"two",reserve=10**18)["held"],1)
        self.assertEqual(q.status()["pending"],0)
        self.assertEqual(q.status()["status"]["warning"],"space_pressure")
        self.assertTrue(self.event.exists())
        self.assertEqual(q.observe(self.view,"three")["staged"],1)

    def test_corrupt_part_retry(self):
        self.stage()
        self.assertEqual(self.transfer(max_chunks=1),"partial")
        part=self.nas/"staging"/"demo"/"sample"/"front.mp4"
        with part.open("r+b") as f:
            f.write(b"x")
        self.assertEqual(self.transfer(),"corrupt")
        self.assertFalse((self.nas/"archive"/"demo"/"sample").exists())
        self.assertEqual(self.transfer(),"verified")

    def test_quota_and_rollover(self):
        self.stage()
        self.assertEqual(self.transfer(quota=100,period="2026-12"),"quota")
        self.assertEqual(self.transfer(quota=400000,period="2026-12"),"quota")
        usage=Queue(self.queue).status()["usage"]
        self.assertLessEqual(usage[0]["reserved_bytes"],400000)
        self.assertEqual(self.transfer(quota=10000000,period="2027-01"),"verified")

    def test_partial_unknown_and_conflict(self):
        q=Queue(self.queue)
        self.assertEqual(q.observe(self.view,"one")["held"],1)
        self.seal()
        (self.event/"rear.mp4").unlink()
        self.assertEqual(q.observe(self.view,"two")["held"],1)
        self.seal()
        q.observe(self.view,"three")
        self.assertEqual(q.observe(self.view,"four")["staged"],1)
        self.clips["rear.mp4"]=b"new"
        self.body=encode(manifest("sample",self.clips))
        self.seal()
        self.assertEqual(q.observe(self.view,"five")["conflict"],1)
        self.assertEqual(self.transfer(),"verified")
        self.assertNotEqual(verify(self.nas/"archive"/"demo"/"sample"),self.body)

    def test_invalid_paths_and_undeclared_files(self):
        obj=json.loads(self.body)
        obj["files"][0]["name"]="../escape"
        with self.assertRaises(ValueError):
            parse(encode(obj))
        self.seal()
        (self.event/"extra").write_bytes(b"x")
        self.assertEqual(Queue(self.queue).observe(self.view,"one")["held"],1)
        (self.event/"extra").unlink()
        (self.event/"front.mp4").unlink()
        (self.event/"front.mp4").symlink_to("/etc/passwd")
        self.assertEqual(Queue(self.queue).observe(self.view,"two")["held"],1)

    def test_orphan_stage_recovery(self):
        q=self.stage()
        q.db.execute("DELETE FROM events")
        q.db.commit()
        self.assertEqual(Queue(self.queue).status()["pending"],1)
        self.assertEqual(self.transfer(),"verified")

    def test_remote_conflict_does_not_starve_later_event(self):
        q=self.stage()
        later=self.view/"later"
        later.mkdir()
        (later/"front.mp4").write_bytes(b"later")
        (later/"manifest.json").write_bytes(encode(manifest("later",{"front.mp4":b"later"})))
        q.observe(self.view,"third")
        q.observe(self.view,"fourth")
        receiver=Receiver(self.nas)
        other=encode(manifest("sample",{"front.mp4":b"other"}))
        req=dict(manifest=base64.b64encode(other).decode())
        receiver.request(dict(req,op="status"))
        receiver.request(dict(req,op="put",name="front.mp4",offset=0,data=base64.b64encode(b"other").decode()))
        receiver.request(dict(req,op="commit"))
        self.assertEqual(self.transfer(),"conflict")
        self.assertEqual(q.status()["quarantined"],1)
        self.assertEqual(self.transfer(),"verified")
        self.assertEqual(verify(self.nas/"archive"/"demo"/"sample"),other)
        self.assertTrue((self.queue/"spool"/"demo"/"sample").exists())

    def test_receiver_conflict_and_corrupt_archive(self):
        self.stage()
        self.assertEqual(self.transfer(),"verified")
        src=self.nas/"archive"/"demo"/"sample"
        r=Receiver(self.nas)
        other=encode(manifest("sample",{"front.mp4":b"changed"}))
        self.assertEqual(r.request(dict(op="status",manifest=base64.b64encode(other).decode()))["state"],"conflict")
        (src/"front.mp4").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            r.request(dict(op="status",manifest=base64.b64encode(self.body).decode()))

if __name__=="__main__":
    unittest.main()
