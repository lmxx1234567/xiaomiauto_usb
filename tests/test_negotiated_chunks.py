"""Opt-in chunk negotiation: unchanged v1 framing, limits and durability."""
import base64
import contextlib
import errno
import io
import json
import os
import subprocess
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xiaomiauto_usb.daemon import SIGNALS
from xiaomiauto_usb.manifest import MAX_CHUNK, LARGE_CHUNK, MAX_MANIFEST, verify
from xiaomiauto_usb.queue import Queue, ProcessTransport, local_transport
from xiaomiauto_usb.receiver import MAX_FRAME, LARGE_FRAME, serve
from xiaomiauto_usb.worker import iteration
from sim.model import encode, manifest


class RecordingTransport:
    def __init__(self, transport, change=lambda reply: reply, after=lambda op,reply: None):
        self.transport, self.change, self.after = transport, change, after
        self.frames = []
        self.sizes = []

    def request(self, frame):
        self.frames.append(frame)
        req = json.loads(frame)
        op = req["op"]
        if op == "put":
            self.sizes.append(len(base64.b64decode(req["data"])))
        reply = self.transport.request(frame)
        self.after(op,reply)
        return self.change(reply) if op == "status" else reply


class TestNegotiatedChunks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.serial = 0

    def staged(self, payloads):
        self.serial += 1
        base = self.root/str(self.serial)
        view = base/"view"
        event = view/"event"
        event.mkdir(parents=True)
        body = encode(manifest("event",payloads))
        for name,data in payloads.items():
            (event/name).write_bytes(data)
        (event/"manifest.json").write_bytes(body)
        q=Queue(base/"queue")
        self.addCleanup(q.db.close)
        q.observe(view,"first")
        self.assertEqual(q.observe(view,"second")["staged"],1)
        return q,base/"nas",body

    def transfer(self,q,nas,*,client=True,server=True,change=lambda reply:reply,
                 after=lambda op,reply:None,**kwargs):
        opts=dict(quota=50_000_000,allow=True,large_chunks=client)
        opts.update(kwargs)
        with local_transport(nas,large_chunks=server) as real:
            t=RecordingTransport(real,change,after)
            result=q.transfer(t,**opts)
        return result,t

    def test_large_frames_keep_legacy_tick_and_accounting(self):
        q,nas,body=self.staged({"clip.mp4":b"a"*(5*LARGE_CHUNK+77)})
        result,first=self.transfer(q,nas,overhead=4096)
        self.assertEqual(result,"partial")
        self.assertEqual(first.sizes,[LARGE_CHUNK]*4)
        self.assertEqual(sum(first.sizes),16*MAX_CHUNK)
        u=q.status()["usage"][0]
        self.assertEqual(u["payload_attempted"],sum(first.sizes))
        self.assertEqual(u["framed_request_bytes"],sum(map(len,first.frames)))
        self.assertEqual(u["reserved_bytes"],sum(len(f)+4096 for f in first.frames))
        result,second=self.transfer(q,nas)
        self.assertEqual(result,"verified")
        self.assertEqual(second.sizes,[LARGE_CHUNK,77])
        self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_all_opt_in_combinations_and_v1_fallback(self):
        for sender,receiver in ((True,False),(False,True),(False,False)):
            with self.subTest(sender=sender,receiver=receiver):
                q,nas,body=self.staged({"clip.mp4":b"a"*(LARGE_CHUNK+1)})
                result,t=self.transfer(q,nas,client=sender,server=receiver)
                self.assertEqual(result,"verified")
                self.assertEqual(t.sizes,[MAX_CHUNK]*4+[1])
                self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_invalid_capabilities_fall_back_never_increase_frame(self):
        for cap in (None, True, "1048576", 1048576.0, -1, 256,
                    {"bytes":LARGE_CHUNK}, 4*LARGE_CHUNK, 2**60):
            with self.subTest(cap=cap):
                q,nas,body=self.staged({"clip.mp4":b"a"*(MAX_CHUNK+123)})
                result,t=self.transfer(q,nas,change=lambda r:r|{"max_chunk_bytes":cap})
                self.assertEqual(result,"verified")
                self.assertEqual(t.sizes,[MAX_CHUNK,123])
                self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_ambiguous_capability_json_is_rejected_by_transport(self):
        script=("import sys;sys.stdin.buffer.readline();"
                "sys.stdout.write('{\"state\":\"pending\",\"max_chunk_bytes\":262144,"
                "\"max_chunk_bytes\":1048576}\\n');sys.stdout.flush()")
        with ProcessTransport([sys.executable,"-c",script]) as t:
            with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
                t.request(b"{}\n")

    def test_byte_budget_and_file_boundaries_with_large_chunks(self):
        q,nas,body=self.staged({"a.mp4":b"a"*(LARGE_CHUNK-7),
                               "b.mp4":b"b"*(2*LARGE_CHUNK)})
        result,t=self.transfer(q,nas,max_chunks=5)
        self.assertEqual(result,"partial")
        self.assertEqual(t.sizes,[LARGE_CHUNK-7,MAX_CHUNK+7])
        self.assertEqual(sum(t.sizes),5*MAX_CHUNK)
        result,t=self.transfer(q,nas,payload_limit=LARGE_CHUNK+17)
        self.assertEqual(result,"partial")
        self.assertEqual(t.sizes,[LARGE_CHUNK,17])
        result,t=self.transfer(q,nas)
        self.assertEqual(result,"verified")
        self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_quota_charged_before_whole_frame_and_not_exceeded(self):
        q,nas,body=self.staged({"clip.mp4":b"a"*LARGE_CHUNK})
        result,t=self.transfer(q,nas,quota=500000)
        self.assertEqual(result,"quota")
        self.assertEqual(t.sizes,[])
        u=q.status()["usage"][0]
        self.assertLessEqual(u["reserved_bytes"],500000)
        self.assertEqual(u["reserved_bytes"],sum(len(f)+4096 for f in t.frames))
        self.assertEqual(u["payload_attempted"],0)
        result,t=self.transfer(q,nas)
        self.assertEqual(result,"verified")
        self.assertEqual(t.sizes,[LARGE_CHUNK])
        self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_mid_transfer_hold_and_changed_budget_remain_per_frame(self):
        for reason in ("hold_hotspot","hold_budget_changed"):
            with self.subTest(reason=reason):
                q,nas,body=self.staged({"clip.mp4":b"a"*(3*LARGE_CHUNK)})
                signals=dict.fromkeys(SIGNALS,True)
                def after(op,reply):
                    if op=="put":
                        if reason=="hold_hotspot":
                            signals["hotspot"]=False
                        else:
                            signals["payload_budget_bytes"]=MAX_CHUNK
                @contextlib.contextmanager
                def connect():
                    with local_transport(nas,large_chunks=True) as real:
                        yield RecordingTransport(real,after=after)
                state=iteration(q,lambda:signals,lambda:contextlib.nullcontext(None),
                                connect,quota=50000000,reserve=0,max_chunks=16,
                                large_chunks=True)
                self.assertEqual(state["transfer"],reason)
                self.assertEqual(q.status()["usage"][0]["payload_attempted"],LARGE_CHUNK)
                self.assertEqual((nas/"staging/demo/event/clip.mp4").stat().st_size,LARGE_CHUNK)
                result,t=self.transfer(q,nas)
                self.assertEqual(result,"verified")
                self.assertEqual(t.sizes,[LARGE_CHUNK]*2)
                self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_lost_ack_then_legacy_resume_matches_independent_hash(self):
        q,nas,body=self.staged({"clip.mp4":b"a"*(2*LARGE_CHUNK+5)})
        def lost(op,reply):
            if op=="put":
                self.assertEqual(reply["offset"],LARGE_CHUNK)
                raise EOFError("injected lost ACK")
        result,t=self.transfer(q,nas,after=lost)
        self.assertEqual(result,"transport_error")
        self.assertEqual(t.sizes,[LARGE_CHUNK])
        self.assertEqual(q.status()["pending"],1)
        # New connection reports its own capability and durable offset. The
        # opt-in sender falls back to legacy sizes without replaying the ACKed bytes.
        result,t=self.transfer(q,nas,server=False)
        self.assertEqual(result,"verified")
        self.assertEqual(t.sizes,[MAX_CHUNK]*4+[5])
        self.assertEqual(q.status()["usage"][0]["payload_attempted"],2*LARGE_CHUNK+5)
        self.assertEqual(verify(nas/"archive/demo/event"),body)

    def serve_frames(self,nas,*requests,large_chunks=False):
        source=io.BytesIO(b"".join(json.dumps(r,separators=(",",":")).encode()+b"\n"
                                   for r in requests))
        out=io.BytesIO()
        serve(nas,source,out,large_chunks=large_chunks)
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_receiver_default_and_opt_in_chunk_size_and_no_false_offset(self):
        data=b"a"*(LARGE_CHUNK+1)
        body=base64.b64encode(encode(manifest("event",{"clip.mp4":data}))).decode()
        status={"op":"status","manifest":body}
        def put(payload):
            return dict(status,op="put",name="clip.mp4",offset=0,
                        data=base64.b64encode(payload).decode())
        nas=self.root/"legacy"
        self.assertEqual(self.serve_frames(nas,status,put(data[:-1])),
                         [{"state":"pending","offsets":{"clip.mp4":0}},{"state":"error"}])
        self.assertFalse((nas/"staging/demo/event/clip.mp4").exists())
        nas=self.root/"large"
        self.assertEqual(self.serve_frames(nas,status,put(data),put(data[:-1]),large_chunks=True),
                         [{"state":"pending","offsets":{"clip.mp4":0},"max_chunk_bytes":LARGE_CHUNK},
                          {"state":"error"},{"state":"offset","offset":LARGE_CHUNK}])
        self.assertEqual((nas/"staging/demo/event/clip.mp4").read_bytes(),data[:-1])

    def test_large_chunk_no_ack_before_failed_fsync_recovery(self):
        nas=self.root/"failed-large"
        data=b"a"*LARGE_CHUNK
        body=base64.b64encode(encode(manifest("event",{"clip.mp4":data}))).decode()
        status={"op":"status","manifest":body}
        put=dict(status,op="put",name="clip.mp4",offset=0,
                 data=base64.b64encode(data).decode())
        part=nas/"staging/demo/event/clip.mp4"
        real=os.fsync
        failed=0
        def fault(fd):
            nonlocal failed
            if part.exists():
                a,b=os.fstat(fd),part.stat()
                if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino) and failed<2:
                    failed+=1
                    raise OSError(errno.EIO,"injected payload fsync")
            return real(fd)
        with patch("xiaomiauto_usb.receiver.os.fsync",side_effect=fault):
            replies=self.serve_frames(nas,put,status,status,dict(status,op="commit"),
                                      large_chunks=True)
        self.assertEqual(failed,2)
        self.assertEqual(replies[:2],[{"state":"error"}]*2)
        self.assertEqual(replies[2],{"state":"pending","offsets":{"clip.mp4":LARGE_CHUNK},
                                     "max_chunk_bytes":LARGE_CHUNK})
        self.assertEqual(replies[3]["state"],"receipt")
        self.assertEqual(verify(nas/"archive/demo/event"),base64.b64decode(body))

    def test_actual_cli_standalone_and_daemon_opt_in(self):
        repo=Path(__file__).resolve().parents[1]
        env=os.environ|{"PYTHONPATH":str(repo)}
        def cmd(module,*args):
            r=subprocess.run([sys.executable,"-P","-m",module,*map(str,args)],
                             cwd=self.root,env=env,check=True,capture_output=True,text=True)
            return json.loads(r.stdout)
        q,nas,body=self.staged({"clip.mp4":b"a"*(2*LARGE_CHUNK)})
        self.assertEqual(cmd("xiaomiauto_usb","transfer",q.root,"--local",nas,"--allow",
                             "--quota",50000000,"--max-chunks",5,"--large-chunks"),"partial")
        u=q.status()["usage"][0]
        self.assertEqual(u["payload_attempted"],5*MAX_CHUNK)
        self.assertEqual(u["reserved_bytes"]-u["framed_request_bytes"],3*4096)
        self.assertEqual(cmd("xiaomiauto_usb","transfer",q.root,"--local",nas,"--allow",
                             "--quota",50000000,"--large-chunks"),"verified")
        self.assertEqual(verify(nas/"archive/demo/event"),body)

        q,nas,body=self.staged({"clip.mp4":b"a"*(5*LARGE_CHUNK)})
        inbox=q.root.parent/"empty-inbox"
        inbox.mkdir()
        sig=q.root.parent/"signals.json"
        sig.write_text(json.dumps(dict.fromkeys(SIGNALS,True)|{"observed_at_unix":time.time()}))
        report=cmd("xiaomiauto_usb.daemon","--queue",q.root,"--inbox",inbox,"--snapshot-kind","fixture",
                   "--signals",sig,"--candidate-profile",
                   repo/"contracts/examples/micam-candidate-profile.json",
                   "--local",nas,"--quota",50000000,"--reserve",0,
                   "--iterations",1,"--large-chunks")
        self.assertEqual(report["transfer"],"partial")
        self.assertEqual(report["policy"]["payload_bytes"],16*MAX_CHUNK)
        u=q.status()["usage"][0]
        self.assertEqual(u["payload_attempted"],4*LARGE_CHUNK)
        self.assertEqual(u["reserved_bytes"]-u["framed_request_bytes"],5*4096)
        result,t=self.transfer(q,nas)
        self.assertEqual(result,"verified")
        self.assertEqual(verify(nas/"archive/demo/event"),body)

    def test_large_frame_crosses_legacy_limit_but_absolute_limit_enforced(self):
        clips={"clip.mp4":b"a"*LARGE_CHUNK}
        clips.update({f"{i:05d}-"+"x"*114:b"x" for i in range(4700)})
        body=encode(manifest("event",clips))
        self.assertLessEqual(len(body),MAX_MANIFEST)
        req={"op":"put","manifest":base64.b64encode(body).decode(),"name":"clip.mp4",
             "offset":0,"data":base64.b64encode(clips["clip.mp4"]).decode()}
        n=len(json.dumps(req,separators=(",",":")).encode())+1
        self.assertGreater(n,MAX_FRAME)
        self.assertLessEqual(n,LARGE_FRAME)
        self.assertEqual(self.serve_frames(self.root/"old",req),[])
        self.assertEqual(self.serve_frames(self.root/"new",req,large_chunks=True),
                         [{"state":"offset","offset":LARGE_CHUNK}])
        output=io.BytesIO()
        serve(self.root/"overflow",io.BytesIO(b" "*LARGE_FRAME+b"\n"),output,large_chunks=True)
        self.assertEqual(output.getvalue(),b"")
        self.assertEqual(list((self.root/"overflow/staging").iterdir()),[])
