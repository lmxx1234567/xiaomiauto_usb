"""Binary control keeps receiver, durability, policy and identity semantics."""
import base64
import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bench.binary_framing import binary_local_transport, compare, fixture
from xiaomiauto_usb.daemon import Inbox, SIGNALS, run
from xiaomiauto_usb.framing import (MAGIC, MAX_HEADER, PREFIX, encode_request,
                                    read_request, serve_binary)
from xiaomiauto_usb.manifest import LARGE_CHUNK, MAX_CHUNK, WIDE_BINARY_CHUNK, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver


class Fragmented(io.BytesIO):
    def read(self,n=-1):
        return super().read(min(n,37))


class TestBinaryFraming(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.view,self.body=fixture(self.root,4)
        self.queue=Queue(self.root/"queue")
        self.addCleanup(self.queue.db.close)
        self.nas=self.root/"nas"
        self.queue.observe(self.view,"one")
        self.assertEqual(self.queue.observe(self.view,"two")["staged"],1)
        self.manifest=base64.b64encode(self.body).decode()

    def req(self,op,**fields):
        return {"op":op,"manifest":self.manifest,**fields}

    def transfer(self,transport,**kwargs):
        return self.queue.transfer(transport,**({"quota":50_000_000,"allow":True,
            "binary_frames":True,"large_chunks":True}|kwargs))

    def restore(self):
        recovered=self.root/"recovered"
        self.assertEqual(Receiver(self.nas).restore("demo","transfer",recovered),
                         self.queue.db.execute("SELECT hash FROM events").fetchone()[0])
        self.assertEqual(verify(recovered),self.body)
        self.assertEqual(self.queue.status()["pending"],0)

    def test_fragmented_binary_payload_and_multiple_frames(self):
        data=bytes(range(256))*100
        one=self.req("put",name="front.mp4",offset=0,data=data)
        two=self.req("status")
        stream=Fragmented(encode_request(one)+encode_request(two))
        self.assertEqual(read_request(stream,LARGE_CHUNK),({k:v for k,v in one.items() if k!="data"},data))
        self.assertEqual(read_request(stream,LARGE_CHUNK),(two,b""))
        self.assertIsNone(read_request(stream,LARGE_CHUNK))

    def test_malformed_and_truncated_prefix_never_reaches_receiver(self):
        valid=encode_request(self.req("put",name="front.mp4",offset=0,data=b"x"*30))
        cases=[b"WRONG"+valid[5:],PREFIX.pack(MAGIC,MAX_HEADER+1,0),
               PREFIX.pack(MAGIC,1,MAX_CHUNK+1),valid[:8],valid[:-1],
               PREFIX.pack(MAGIC,0,0)]
        raw=b'{"op":"status","op":"put","manifest":"x"}'
        cases.append(PREFIX.pack(MAGIC,len(raw),0)+raw)
        raw=json.dumps(self.req("status")).encode()
        cases.append(PREFIX.pack(MAGIC,len(raw),1)+raw+b"x")
        raw=json.dumps(self.req("put",name="front.mp4",offset=0)).encode()
        cases.append(PREFIX.pack(MAGIC,len(raw),0)+raw)
        for index,frame in enumerate(cases):
            with self.subTest(index=index):
                root=self.root/f"malformed-{index}"
                output=io.BytesIO()
                serve_binary(root,io.BytesIO(frame),output)
                self.assertEqual(output.getvalue(),b"")
                self.assertFalse(any((root/"staging").iterdir()))
                self.assertFalse(any((root/"archive").iterdir()))

    def test_wrong_mode_and_version_fail_closed(self):
        with local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"transport_error")
        self.assertFalse(any((self.nas/"staging").iterdir()))
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t,binary_frames=False),"transport_error")
        self.assertEqual(self.queue.status()["pending"],1)
        with binary_local_transport(self.nas,large_chunks=True) as t:
            request=t.request
            ops=[]
            def wrong_version(frame):
                header,_=read_request(io.BytesIO(frame),LARGE_CHUNK)
                ops.append(header["op"])
                return request(frame)|{"binary_version":True}
            t.request=wrong_version
            self.assertEqual(self.transfer(t),"transport_error")
            self.assertEqual(ops,["status"])
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"],0)

    def test_chunk_negotiation_and_durable_quota_precharges_actual_frames(self):
        # A binary receiver without the large-chunk opt-in still has the
        # same exact legacy byte budget.
        frames=[]
        with binary_local_transport(self.nas) as t:
            request=t.request
            def charged(frame):
                header,payload=read_request(io.BytesIO(frame),MAX_CHUNK)
                frames.append((header["op"],len(frame),len(payload)))
                with sqlite3.connect(self.queue.root/"queue.sqlite") as db:
                    self.assertEqual(db.execute("SELECT framed,reserved FROM usage").fetchone(),
                        (sum(x[1] for x in frames),sum(x[1]+4096 for x in frames)))
                return request(frame)
            t.request=charged
            self.assertEqual(self.transfer(t,max_chunks=1),"partial")
        self.assertEqual([x[2] for x in frames],[0,MAX_CHUNK])
        self.assertEqual(self.transfer_quota_hold(), "quota")
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"verified")
        self.restore()

    def transfer_quota_hold(self):
        reserved=self.queue.status()["usage"][0]["reserved_bytes"]
        with binary_local_transport(self.nas,large_chunks=True) as t:
            t.request=lambda _:self.fail("frame emitted without available quota")
            return self.transfer(t,quota=reserved)

    def test_disconnect_after_put_then_resume_same_offsets(self):
        with binary_local_transport(self.nas,large_chunks=True) as t:
            request=t.request
            def drop(frame):
                header,payload=read_request(io.BytesIO(frame),LARGE_CHUNK)
                reply=request(frame)
                if header["op"]=="put":
                    self.assertEqual(reply["offset"],len(payload))
                    raise EOFError("synthetic lost acknowledgement")
                return reply
            t.request=drop
            self.assertEqual(self.transfer(t),"transport_error")
        self.assertEqual(self.queue.status()["pending"],1)
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"],4*1048576)
        self.restore()

    def test_lost_receipt_then_reconcile_existing_archive(self):
        with binary_local_transport(self.nas,large_chunks=True) as t:
            request=t.request
            def drop(frame):
                header,_=read_request(io.BytesIO(frame),LARGE_CHUNK)
                reply=request(frame)
                if header["op"]=="commit":
                    self.assertEqual(reply["state"],"receipt")
                    raise EOFError("synthetic lost receipt")
                return reply
            t.request=drop
            self.assertEqual(self.transfer(t),"transport_error")
        self.assertEqual(self.queue.status()["pending"],1)
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"],4*1048576)
        self.restore()

    def test_corrupt_payload_rejected_and_retried(self):
        corrupted=False
        with binary_local_transport(self.nas,large_chunks=True) as t:
            request=t.request
            def corrupt(frame):
                nonlocal corrupted
                header,payload=read_request(io.BytesIO(frame),LARGE_CHUNK)
                if header["op"]=="put" and not corrupted:
                    corrupted=True
                    frame=encode_request(header|{"data":bytes([payload[0]^1])+payload[1:]})
                return request(frame)
            t.request=corrupt
            self.assertEqual(self.transfer(t),"corrupt")
        self.assertFalse((self.nas/"archive"/"demo"/"transfer").exists())
        self.assertEqual(self.queue.status()["pending"],1)
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"verified")
        self.restore()

    def test_policy_recheck_between_frames(self):
        allowed=True
        ops=[]
        with binary_local_transport(self.nas,large_chunks=True) as t:
            request=t.request
            def hold(frame):
                nonlocal allowed
                header,_=read_request(io.BytesIO(frame),LARGE_CHUNK)
                ops.append(header["op"])
                answer=request(frame)
                if header["op"]=="put":
                    allowed=False
                return answer
            t.request=hold
            self.assertEqual(self.transfer(t,permit=lambda:"ready" if allowed else "hold_hotspot"),"hold_hotspot")
        self.assertEqual(ops,["status","put"])
        with binary_local_transport(self.nas,large_chunks=True) as t:
            self.assertEqual(self.transfer(t),"verified")
        self.restore()

    def daemon(self, *, parallel, factory, binary_frames=True, wide_binary=False):
        inbox=self.root/"inbox"
        inbox.mkdir(exist_ok=True)
        signals=lambda:dict.fromkeys(SIGNALS,True)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            run(self.queue,Inbox(self.queue,inbox,kind="fixture"),signals,
                lambda:factory(self.nas,large_chunks=True),profile=None,
                quota=50_000_000,reserve=0,poll=.01,iterations=60 if parallel else 2,
                reuse_ssh=True,large_chunks=True,binary_frames=binary_frames,wide_binary=wide_binary,
                parallel=parallel,capture_signals=signals)
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_binary_parallel_daemon_receipt_and_restore(self):
        rows=self.daemon(parallel=True,factory=binary_local_transport)
        self.assertTrue(any(row.get("role")=="uploader" and row["transfer"]=="verified" for row in rows))
        self.restore()

    def test_binary_serial_daemon_receipt_and_restore(self):
        rows=self.daemon(parallel=False,factory=binary_local_transport)
        self.assertEqual(rows[0]["transfer"],"verified")
        self.restore()

    def test_binary_daemon_never_downgrades_to_legacy(self):
        rows=self.daemon(parallel=False,factory=local_transport)
        self.assertTrue(all(row["transfer"]=="transport_error" for row in rows))
        self.assertEqual(self.queue.status()["pending"],1)
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"],0)

    def test_bench_cli_binary_requires_explicit_ssh_endpoint(self):
        p=subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
            "--queue",str(self.root/"cli-queue"),"--inbox",str(self.root/"unused"),
            "--signals",str(self.root/"unused-signals"),"--candidate-profile",str(self.root/"unused-profile"),
            "--quota","10000000","--reserve","0","--local",str(self.nas),"--binary-frames"],
            capture_output=True,text=True,env=os.environ|{
                "PYTHONPATH":str(Path(__file__).resolve().parents[1])})
        self.assertEqual(p.returncode,2)
        self.assertIn("--binary-frames requires an explicitly configured SSH receiver",p.stderr)
        self.assertFalse((self.root/"cli-queue").exists())

    def test_wide_parallel_daemon_explicit_optin(self):
        # Track actual emitted payload widths without changing the tick budget.
        sizes=[]
        def factory(target,*,large_chunks):
            t=binary_local_transport(target,large_chunks=large_chunks,wide_binary=True)
            request=t.request
            def record(frame):
                header,data=read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)
                if header["op"]=="put":
                    sizes.append(len(data))
                return request(frame)
            t.request=record
            return t
        rows=self.daemon(parallel=True,factory=factory,wide_binary=True)
        self.assertTrue(any(row.get("role")=="uploader" and row["transfer"]=="verified" for row in rows))
        self.assertEqual(sum(sizes),4*LARGE_CHUNK)
        self.assertGreater(max(sizes),LARGE_CHUNK)
        self.restore()

    def test_wide_daemon_serial_path(self):
        sizes=[]
        def factory(target,*,large_chunks):
            t=binary_local_transport(target,large_chunks=large_chunks,wide_binary=True)
            request=t.request
            def record(frame):
                header,data=read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)
                if header["op"]=="put": sizes.append(len(data))
                return request(frame)
            t.request=record
            return t
        rows=self.daemon(parallel=False,factory=factory,wide_binary=True)
        self.assertEqual(rows[0]["transfer"],"verified")
        self.assertGreater(max(sizes),LARGE_CHUNK)
        self.assertEqual(sum(sizes),4*LARGE_CHUNK)
        self.restore()

    def test_wide_cli_rejects_missing_explicit_flags_before_queue_creation(self):
        for flags in ([],["--large-chunks"],["--binary-frames"]):
            result=subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
                "--queue",str(self.root/"cli-wide"),"--inbox",str(self.root/"unused"),
                "--signals",str(self.root/"unused-signals"),"--candidate-profile",str(self.root/"unused-profile"),
                "--quota","10000000","--reserve","0","--ssh","example.invalid",
                "--known-hosts","unused","--identity","unused","--wide-binary",*flags],
                capture_output=True,text=True,env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1])})
            self.assertEqual(result.returncode,2)
            self.assertIn("--wide-binary requires",result.stderr)
            self.assertFalse((self.root/"cli-wide").exists())

    def test_status_reuse_cli_rejects_without_wide_ssh_before_queue_creation(self):
        result=subprocess.run([sys.executable,"-P","-m","xiaomiauto_usb.daemon",
            "--queue",str(self.root/"cli-status"),"--inbox",str(self.root/"unused"),
            "--signals",str(self.root/"unused-signals"),"--candidate-profile",str(self.root/"unused-profile"),
            "--quota","10000000","--reserve","0","--local",str(self.nas),"--reuse-status"],
            capture_output=True,text=True,env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1])})
        self.assertEqual(result.returncode,2)
        self.assertIn("--reuse-status requires explicit wide binary SSH mode",result.stderr)
        self.assertFalse((self.root/"cli-status").exists())

    def test_wide_request_requires_both_explicit_opt_ins(self):
        req=self.req("put",name="front.mp4",offset=0,data=b"x"*WIDE_BINARY_CHUNK)
        with self.assertRaises(ValueError):
            encode_request(req)
        frame=encode_request(req,wide_binary=True)
        self.assertEqual(len(read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)[1]),WIDE_BINARY_CHUNK)
        with self.assertRaises(ValueError):
            read_request(io.BytesIO(frame),LARGE_CHUNK)
        with self.assertRaises(ValueError):
            read_request(io.BytesIO(PREFIX.pack(MAGIC,1,WIDE_BINARY_CHUNK+1)),WIDE_BINARY_CHUNK)
        with self.assertRaises(ValueError):
            self.queue.transfer(None,quota=10000000,wide_binary=True)
        with self.assertRaises(ValueError):
            serve_binary(self.nas,io.BytesIO(),io.BytesIO(),wide_binary=True)
        for wide_receiver,wide_sender,expected in ((False,True,LARGE_CHUNK),
                (True,False,MAX_CHUNK),(True,True,2*LARGE_CHUNK)):
            target=self.root/f"width-{wide_receiver}-{wide_sender}"
            sizes=[]
            with binary_local_transport(target,large_chunks=True,wide_binary=wide_receiver) as t:
                request=t.request
                def record(frame):
                    header,payload=read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)
                    if header["op"]=="put":
                        sizes.append(len(payload))
                    return request(frame)
                t.request=record
                self.assertEqual(self.transfer(t,wide_binary=wide_sender,payload_limit=2*LARGE_CHUNK),"partial")
            self.assertEqual(max(sizes),expected)
            self.assertEqual(sum(sizes),2*LARGE_CHUNK)
        self.assertEqual(self.queue.status()["pending"],1)

    def test_wide_precharge_and_resume_after_lost_ack(self):
        frames=[]
        with binary_local_transport(self.nas,large_chunks=True,wide_binary=True) as t:
            request=t.request
            def lost(frame):
                header,payload=read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)
                frames.append((len(frame),len(payload)))
                with sqlite3.connect(self.queue.root/"queue.sqlite") as db:
                    self.assertEqual(db.execute("SELECT framed,reserved FROM usage").fetchone(),
                        (sum(x[0] for x in frames),sum(x[0]+4096 for x in frames)))
                reply=request(frame)
                if header["op"]=="put":
                    self.assertGreater(len(payload),LARGE_CHUNK)
                    raise EOFError("synthetic lost acknowledgement")
                return reply
            t.request=lost
            self.assertEqual(self.transfer(t,wide_binary=True),"transport_error")
        reserved=self.queue.status()["usage"][0]["reserved_bytes"]
        with binary_local_transport(self.nas,large_chunks=True,wide_binary=True) as t:
            request=t.request
            t.request=lambda _:self.fail("frame emitted without available quota")
            self.assertEqual(self.transfer(t,wide_binary=True,quota=reserved),"quota")
            t.request=request
            self.assertEqual(self.transfer(t,wide_binary=True),"verified")
        self.assertEqual(self.queue.status()["usage"][0]["payload_attempted"],4*LARGE_CHUNK)
        self.restore()

    def test_wide_policy_recheck_before_commit(self):
        allowed=True
        with binary_local_transport(self.nas,large_chunks=True,wide_binary=True) as t:
            request=t.request
            def hold(frame):
                nonlocal allowed
                header,payload=read_request(io.BytesIO(frame),WIDE_BINARY_CHUNK)
                reply=request(frame)
                if header["op"]=="put":
                    self.assertGreater(len(payload),LARGE_CHUNK)
                    allowed=False
                return reply
            t.request=hold
            self.assertEqual(self.transfer(t,wide_binary=True,permit=lambda:"ready" if allowed else "hold_hotspot"),"hold_hotspot")
        self.assertEqual(self.queue.status()["pending"],1)
        self.assertFalse((self.nas/"archive"/"demo"/"transfer").exists())
        with binary_local_transport(self.nas,large_chunks=True,wide_binary=True) as t:
            self.assertEqual(self.transfer(t,wide_binary=True),"verified")
        self.restore()

    def test_matched_wide_control(self):
        lab=self.root/"wide-ab"
        lab.mkdir()
        def connect_for(mode,target):
            return lambda:binary_local_transport(target,large_chunks=True,wide_binary=mode=="wide")
        result=compare(lab,connect_for,size_mib=8,repeats=1,wide=True)
        small,wide=result["median"]["binary"],result["median"]["wide"]
        self.assertEqual(small["ticks"],wide["ticks"])
        self.assertLess(wide["put_count"],small["put_count"])
        self.assertLess(wide["request_count"],small["request_count"])
        self.assertLess(wide["reserved_bytes"],small["reserved_bytes"])

    def test_matched_local_durability_control(self):
        lab=self.root/"ab"
        lab.mkdir()
        def connect_for(mode,target):
            factory=binary_local_transport if mode=="binary" else local_transport
            return lambda:factory(target,large_chunks=True)
        result=compare(lab,connect_for,size_mib=4,repeats=1)
        base,binary=result["median"]["base64"],result["median"]["binary"]
        self.assertEqual(base["payload_bytes"],binary["payload_bytes"])
        self.assertEqual(base["put_count"],binary["put_count"])
        self.assertLess(binary["framed_request_bytes"],base["framed_request_bytes"])
