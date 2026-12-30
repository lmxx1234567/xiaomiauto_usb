"""Post-review regression: bounded hashing and policy, no loss hidden by rotation."""
import contextlib
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from xiaomiauto_usb.manifest import MAX_CHUNK, hash_file, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.worker import iteration
from xiaomiauto_usb.daemon import SIGNALS
from sim.model import encode, manifest


class TestReview(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.view=self.root/"view"
        self.event=self.view/"e"
        self.event.mkdir(parents=True)
        self.q=Queue(self.root/"queue")
        self.nas=self.root/"nas"
        self.data=b"x"*(MAX_CHUNK*4)
        (self.event/"front.mp4").write_bytes(self.data)
        (self.event/"manifest.json").write_bytes(encode(manifest("e",{"front.mp4":self.data})))

    def tearDown(self):
        self.q.db.close()
        self.temp.cleanup()

    def stage(self):
        self.q.observe(self.view,"one")
        self.assertEqual(self.q.observe(self.view,"two")["staged"],1)

    def test_idle_does_not_start_receiver_and_policy_mid_transfer(self):
        signals=dict.fromkeys(SIGNALS,True)
        starts=[]
        def forbidden():
            self.fail("receiver started while idle")
        self.assertEqual(iteration(self.q,lambda:signals,lambda:contextlib.nullcontext(None),
                                   forbidden,quota=10000000,reserve=0,max_chunks=16)["transfer"],"idle")
        self.stage()
        @contextlib.contextmanager
        def connect():
            starts.append(1)
            with local_transport(self.nas) as real:
                class Flip:
                    def request(self,frame):
                        res=real.request(frame)
                        if json.loads(frame)["op"]=="put":
                            signals["recording_headroom"]=False
                        return res
                yield Flip()
        args=dict(quota=10000000,reserve=0,max_chunks=16)
        self.assertEqual(iteration(self.q,lambda:signals,lambda:contextlib.nullcontext(None),connect,**args)["transfer"],"hold_recording_headroom")
        self.assertEqual(self.q.status()["usage"][0]["payload_attempted"],MAX_CHUNK)
        self.assertEqual(iteration(self.q,lambda:signals,lambda:contextlib.nullcontext(None),forbidden,**args)["transfer"],"hold_recording_headroom")
        signals["recording_headroom"]=True
        @contextlib.contextmanager
        def resume():
            starts.append(1)
            with local_transport(self.nas) as real:
                yield real
        self.assertEqual(iteration(self.q,lambda:signals,lambda:contextlib.nullcontext(None),resume,**args)["transfer"],"verified")
        self.assertEqual(len(starts),2)
        self.assertEqual((self.nas/"archive"/"demo"/"e"/"front.mp4").read_bytes(),self.data)

    def test_corruption_after_staging_quarantines(self):
        self.stage()
        with (self.q.spool/"demo"/"e"/"front.mp4").open("r+b") as f:
            f.seek(-1,2)
            f.write(b"!")
        with local_transport(self.nas) as t:
            self.assertEqual(self.q.transfer(t,allow=True,quota=10000000),"invalid_spool")
        self.assertFalse((self.nas/"archive"/"demo"/"e").exists())
        self.assertEqual(self.q.status()["quarantined"],1)

    def test_low_space_then_rotation_is_reported(self):
        self.q.observe(self.view,"one")
        self.q.observe(self.view,"two",reserve=10**18)
        self.assertEqual(self.q.status()["unarchived_space_pressure"],1)
        shutil.rmtree(self.event)
        self.q.observe(self.view,"three")
        status=self.q.status()
        self.assertEqual(status["possible_source_gaps"],1)
        self.assertEqual(status["verified"],0)

    def test_transfer_no_rehash_on_each_tick(self):
        self.stage()
        with patch("xiaomiauto_usb.manifest.hash_file",wraps=hash_file) as hashed:
            for _ in range(4):
                with local_transport(self.nas) as t:
                    result=self.q.transfer(t,quota=10000000,allow=True,max_chunks=1)
            self.assertEqual(result,"verified")
            self.assertEqual(hashed.call_count,0)
        self.assertEqual(verify(self.nas/"archive"/"demo"/"e"),
                         (self.event/"manifest.json").read_bytes())
