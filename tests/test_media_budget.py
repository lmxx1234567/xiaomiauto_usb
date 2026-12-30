"""Composite proof: one boot-side stream ceiling across disposable media."""
import base64
import contextlib
from pathlib import Path
import secrets
import socket
import tempfile
import threading
import unittest

from sim.media_service import Appliance, MediaRegistry, MountProof
from sim.model import encode, manifest
from sim.paired_archive import (HANDSHAKE_BYTES, REQUEST_OVERHEAD, RESPONSE_BOUND,
                                PairedClient, authenticated_receiver)
from sim.paired_meter import StreamMeter
from sim.paired_transport import Mode, Path as Route, ReceiverModel
from xiaomiauto_usb.framing import encode_request
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.receiver import Receiver


class TestMediaBudget(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.boot=self.root/"boot"
        self.boot.mkdir()
        self.registry=MediaRegistry(self.boot/"registry",Appliance("demo","fixture-wifi","fixture-pair"))
        self.addCleanup(self.registry.close)
        self.a,self.b=(MountProof(secrets.token_hex(16),secrets.token_hex(16)) for _ in range(2))
        self.key=secrets.token_bytes(32)
        self.pair=b"fixture-pair"
        self.path=Route(Mode.SUBNET,b"fixture-destination",1)
        self.nas=self.root/"nas"
        self.receiver=Receiver(self.nas,large_chunks=True,wide_binary=True)

    def meter(self,quota,period="2020-01"):
        meter=StreamMeter(self.boot/"meter",period,quota)
        self.addCleanup(meter.close)
        return meter

    def commission(self,medium):
        self.assertTrue(self.registry.begin_commission(medium,service_verified=True))
        self.assertTrue(self.registry.commit_commission(medium,ready_verified=True))

    def stage(self,medium,label):
        name=self.registry.event_id(medium,"event")
        root=self.root/label
        event=root/"view"/name
        event.mkdir(parents=True)
        content=b"synthetic bytes"*32768
        body=encode(manifest(name,{"front.mp4":content}))
        (event/"front.mp4").write_bytes(content)
        (event/"manifest.json").write_bytes(body)
        queue=Queue(root/"queue")
        self.addCleanup(queue.db.close)
        queue.observe(event.parent,"one")
        self.assertEqual(queue.observe(event.parent,"two")["staged"],1)
        self.assertTrue(self.registry.remember_scan(medium,"two",1))
        return queue,name,body

    @contextlib.contextmanager
    def connection(self,meter):
        local,remote=socket.socketpair()
        model=ReceiverModel(self.pair,self.key,self.path.mode,self.path.destination)
        errors=[]
        def serve():
            with remote:
                try:
                    authenticated_receiver(remote,model,lambda:self.path,self.receiver,"demo")
                except Exception as exc:
                    errors.append(type(exc).__name__)
        thread=threading.Thread(target=serve,daemon=True)
        thread.start()
        try:
            client=PairedClient(local,lambda:self.path,self.pair,self.key,meter=meter)
            try:
                yield client,model,errors
            finally:
                client.close()
        finally:
            local.close()
            thread.join(timeout=6)
            self.assertFalse(thread.is_alive())

    def transfer(self,queue,medium,client,period="2020-01"):
        result=queue.transfer(client,quota=100_000_000,period=period,
             allow=self.registry.state(medium)=="ready",permit=lambda:self.registry.state(medium),
             binary_frames=True,large_chunks=True,wide_binary=True)
        self.assertTrue(self.registry.remember_pending(medium,queue.status()["pending"]))
        return result

    def restore(self,name,body):
        restored=self.root/("restore-"+name)
        Receiver(self.nas).restore("demo",name,restored)
        self.assertEqual(verify(restored),body)

    def test_shared_ceiling_denies_new_medium_and_persists_across_reconnect(self):
        self.commission(self.a)
        qa,aname,abody=self.stage(self.a,"a")
        first=self.meter(100_000_000)
        with self.connection(first) as (client,model,errors):
            self.assertEqual(self.transfer(qa,self.a,client),"verified")
        self.assertFalse(errors)
        used=first.usage()
        self.assertGreater(sum(used),len(abody))
        self.restore(aname,abody)

        # B has a fresh medium-local queue with no prior charge. The boot-side
        # ceiling cannot reset with it. Permit only the new handshake and one
        # byte less than its first bounded archive-request reservation.
        self.commission(self.b)
        qb,bname,bbody=self.stage(self.b,"b")
        self.assertEqual(qb.status()["usage"],[])
        self.assertNotEqual(aname,bname)
        status=encode_request({"op":"status","manifest":base64.b64encode(bbody).decode()},
                              wide_binary=True)
        cap=sum(used)+sum(HANDSHAKE_BYTES)+len(status)+REQUEST_OVERHEAD+RESPONSE_BOUND-1
        second=self.meter(cap)
        self.assertEqual(second.usage(),used)
        with self.connection(second) as (client,model,errors):
            self.assertEqual(self.transfer(qb,self.b,client),"quota")
        self.assertEqual(model.received,0)
        self.assertEqual(second.usage(),tuple(u+h for u,h in zip(used,HANDSHAKE_BYTES)))
        self.assertEqual(qb.status()["pending"],1)
        self.assertEqual(verify(qb.spool/"demo"/bname),bbody)
        self.assertFalse((self.nas/"archive"/"demo"/bname).exists())
        self.assertFalse((self.nas/"staging"/"demo"/bname).exists())
        self.assertEqual(self.registry.inventory()[1]["last_pending"],1)

        # A new trusted accounting month is an explicit independent boundary,
        # not caused by the media change. B can now complete. Old charges
        # remain recorded and must not be used again by rolling time back.
        third=self.meter(100_000_000,"2020-02")
        with self.connection(third) as (client,model,errors):
            self.assertEqual(self.transfer(qb,self.b,client,"2020-02"),"verified")
        self.assertFalse(errors)
        self.restore(bname,bbody)
        self.assertEqual(second.usage(),tuple(u+h for u,h in zip(used,HANDSHAKE_BYTES)))
        with self.assertRaises(ValueError):
            second.reserve(1,1)
        self.assertEqual(self.registry.appliance().receiver_pair,"fixture-pair")
        self.assertEqual([row["last_pending"] for row in self.registry.inventory()],[0,0])


if __name__=="__main__":
    unittest.main()
