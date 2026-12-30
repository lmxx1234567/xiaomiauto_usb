import dataclasses
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest

from sim.media_service import Appliance, MountProof, MediaRegistry
from sim.model import encode, manifest
from xiaomiauto_usb.manifest import digest, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver


def proof():
    return MountProof(secrets.token_hex(16),secrets.token_hex(16))


class TestMediaRegistry(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.appliance=Appliance("demo","synthetic-wifi","synthetic-pair")
        self.a,self.b=proof(),proof()
        self.registry=self.reopen()

    def reopen(self):
        store=MediaRegistry(self.root/"boot",self.appliance)
        self.addCleanup(store.close)
        return store

    def commission(self, medium):
        self.assertTrue(self.registry.begin_commission(medium,service_verified=True))
        self.assertEqual(self.registry.state(medium),"commissioning")
        self.assertTrue(self.registry.commit_commission(medium,ready_verified=True))
        self.assertEqual(self.registry.state(medium),"ready")

    def test_unknown_missing_and_wrong_fingerprint_never_ready(self):
        self.assertEqual(self.registry.state(None),"missing")
        self.assertEqual(self.registry.state(self.a),"unrecognized")
        self.assertFalse(self.registry.begin_commission(self.a,service_verified=False))
        self.assertFalse(self.registry.commit_commission(self.a,ready_verified=True))
        self.commission(self.a)
        self.assertIsNone(self.registry.inventory()[0]["last_pending"])
        self.assertEqual(self.registry.state(None),"missing")
        wrong=dataclasses.replace(self.a,fingerprint=secrets.token_hex(16))
        self.assertEqual(self.registry.state(wrong),"unrecognized")
        self.assertFalse(self.registry.begin_commission(wrong,service_verified=True))
        cloned=dataclasses.replace(self.a,medium=secrets.token_hex(16))
        self.assertFalse(self.registry.begin_commission(cloned,service_verified=True))
        self.assertFalse(self.registry.remember_scan(wrong,"cursor",0))
        self.assertFalse(self.registry.remember_scan(None,"cursor",0))
        self.assertIsNone(self.registry.inventory()[0]["last_pending"])

    def test_interrupted_commission_and_generation_reconcile(self):
        self.commission(self.a)
        self.assertTrue(self.registry.remember_scan(self.a,"cursor-a",1))
        self.assertTrue(self.registry.begin_commission(self.b,service_verified=True))
        current=self.reopen()
        self.assertEqual(current.state(self.a),"inactive")
        self.assertEqual(current.state(self.b),"commissioning")
        self.assertFalse(current.select_known(self.a,service_verified=True))
        self.assertFalse(current.commit_commission(self.b,ready_verified=False))
        self.assertTrue(current.begin_commission(self.b,service_verified=True))
        self.assertTrue(current.commit_commission(self.b,ready_verified=True))
        self.assertTrue(current.commit_commission(self.b,ready_verified=True))
        self.assertEqual(current.appliance(),self.appliance)
        self.assertEqual([(i["generation"],i["cursor"],i["last_pending"]) for i in current.inventory()],
                         [(1,"cursor-a",1),(2,None,None)])
        self.assertFalse(current.remember_scan(self.a,"wrong",0))
        self.assertTrue(current.select_known(self.a,service_verified=True))
        self.assertFalse(current.commit_commission(self.b,ready_verified=True))
        self.assertEqual(current.state(self.a),"ready")

    def test_cancel_unavailable_candidate_before_reselecting_A(self):
        self.commission(self.a)
        self.registry.remember_scan(self.a,"cursor-a",1)
        self.assertTrue(self.registry.begin_commission(self.b,service_verified=True))
        self.assertFalse(self.registry.cancel_commission(self.b,service_verified=False))
        self.assertTrue(self.registry.cancel_commission(self.b,service_verified=True))
        self.assertEqual(self.reopen().state(self.b),"cancelled")
        self.assertFalse(self.registry.commit_commission(self.b,ready_verified=True))
        self.assertTrue(self.registry.select_known(self.a,service_verified=True))
        self.assertEqual(self.registry.inventory()[0]["last_pending"],1)
        self.assertTrue(self.registry.begin_commission(self.b,service_verified=True))
        self.assertTrue(self.registry.commit_commission(self.b,ready_verified=True))
        self.assertEqual(len(self.registry.inventory()),2)

    def test_boot_identity_cannot_implicitly_change(self):
        self.commission(self.a)
        other=dataclasses.replace(self.appliance,receiver_pair="different")
        with self.assertRaises(ValueError):
            MediaRegistry(self.root/"boot",other)
        self.assertEqual(self.reopen().appliance(),self.appliance)
        self.assertEqual(self.registry.state(self.a),"ready")

    def test_commit_failure_rolls_back_medium_and_selection(self):
        self.commission(self.a)
        self.registry.begin_commission(self.b,service_verified=True)
        self.registry.db.execute("""CREATE TRIGGER injected BEFORE UPDATE ON appliance
          WHEN NEW.selected IS NOT NULL BEGIN SELECT RAISE(ABORT,'fixture'); END""")
        self.registry.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.registry.commit_commission(self.b,ready_verified=True)
        self.assertEqual(self.reopen().state(self.b),"commissioning")
        self.assertEqual(self.registry.state(self.a),"inactive")
        self.registry.db.execute("DROP TRIGGER injected")
        self.registry.db.commit()
        self.assertTrue(self.registry.commit_commission(self.b,ready_verified=True))

    def test_competing_commission_starts_single_pending_medium(self):
        self.commission(self.a)
        self.registry.remember_scan(self.a,"a1",1)
        barrier=threading.Barrier(2)
        outcomes,errors=[],[]
        def worker(candidate):
            try:
                store=MediaRegistry(self.root/"boot",self.appliance)
                try:
                    barrier.wait(timeout=5)
                    outcomes.append(store.begin_commission(candidate,service_verified=True))
                finally:
                    store.close()
            except Exception as exc:
                errors.append(exc)
        threads=[threading.Thread(target=worker,args=(p,)) for p in (self.b,proof())]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
            self.assertFalse(t.is_alive())
        self.assertFalse(errors)
        self.assertEqual(sorted(outcomes),[False,True])
        self.assertEqual(self.registry.inventory()[0]["last_pending"],1)
        self.assertEqual(self.registry.state(self.a),"inactive")
        self.assertEqual(len(self.registry.inventory()),2)

    def test_commission_process_exit_before_ack(self):
        code=("import os,sys; from sim.media_service import Appliance,MountProof,MediaRegistry; "
              "r=MediaRegistry(sys.argv[1],Appliance('demo','synthetic-wifi','synthetic-pair')); "
              "p=MountProof(sys.argv[2],sys.argv[3]); assert r.begin_commission(p,service_verified=True); "
              "assert r.commit_commission(p,ready_verified=True); os._exit(0)")
        subprocess.run([sys.executable,"-c",code,str(self.root/"boot"),*self.a.fields()],check=True)
        self.assertEqual(self.reopen().state(self.a),"ready")
        self.assertTrue(self.registry.commit_commission(self.a,ready_verified=True))
        self.assertEqual(len(self.registry.inventory()),1)

    def stage(self, medium, queue, view, original, content, cursor):
        name=self.registry.event_id(medium,original)
        event=view/name
        event.mkdir(parents=True)
        files={"front.mp4":content}
        body=encode(manifest(name,files))
        (event/"front.mp4").write_bytes(content)
        (event/"manifest.json").write_bytes(body)
        self.assertEqual(queue.observe(view,cursor+"a")["held"],1)
        self.assertEqual(queue.observe(view,cursor+"b")["staged"],1)
        self.assertTrue(self.registry.remember_scan(medium,cursor,queue.status()["pending"]))
        return name,body

    def transfer(self, queue, medium, transport):
        result=queue.transfer(transport,quota=20_000_000,allow=self.registry.state(medium)=="ready",
                              permit=lambda:self.registry.state(medium))
        self.registry.remember_pending(medium,queue.status()["pending"])
        return result

    def test_two_drive_replacement_preserves_pending_and_isolates_stale_receipt(self):
        nas=self.root/"nas"
        self.commission(self.a)
        qa=Queue(self.root/"drive-a"/"queue")
        self.addCleanup(qa.db.close)
        # Same original event id and content will be reused on B.
        content=b"same fixture source bytes"*4096
        aname,abody=self.stage(self.a,qa,self.root/"drive-a"/"view","reused",content,"a1")
        with local_transport(nas) as t:
            self.assertEqual(self.transfer(qa,self.a,t),"verified")
        apending,apending_body=self.stage(self.a,qa,self.root/"drive-a"/"pending","pending",b"pending-a","a2")
        # No real mount operations: distinct disposable roots represent media.
        self.assertEqual(self.registry.state(None),"missing")
        self.assertEqual(self.registry.inventory()[0]["last_pending"],1)
        self.assertEqual(self.registry.state(self.b),"unrecognized")
        with self.assertRaises(PermissionError):
            self.registry.event_id(self.b,"reused")
        self.assertTrue(self.registry.begin_commission(self.b,service_verified=True))
        self.registry=self.reopen()
        self.assertEqual(self.registry.state(self.b),"commissioning")
        self.assertTrue(self.registry.commit_commission(self.b,ready_verified=True))
        qb=Queue(self.root/"drive-b"/"queue")
        self.addCleanup(qb.db.close)
        bname,bbody=self.stage(self.b,qb,self.root/"drive-b"/"view","reused",content,"b1")
        self.assertNotEqual(aname,bname)
        self.assertNotEqual(digest(abody),digest(bbody))
        class OldReceipt:
            def request(self, frame):
                return {"state":"receipt","receipt":digest(abody)}
        self.assertEqual(self.transfer(qb,self.b,OldReceipt()),"invalid_receipt")
        self.assertEqual(qb.status()["pending"],1)
        self.assertEqual(verify(qb.spool/"demo"/bname),bbody)
        with local_transport(nas) as t:
            self.assertEqual(self.transfer(qb,self.b,t),"verified")
        receiver=Receiver(nas)
        receiver.restore("demo",bname,self.root/"restore-b")
        self.assertEqual(verify(self.root/"restore-b"),bbody)
        self.assertEqual(self.registry.inventory()[0]["last_pending"],1)
        self.assertEqual(self.registry.state(self.a),"inactive")
        self.assertEqual(verify(qa.spool/"demo"/apending),apending_body)
        self.assertTrue(self.registry.select_known(self.a,service_verified=True))
        self.assertEqual(self.registry.event_id(self.a,"pending"),apending)
        with local_transport(nas) as t:
            self.assertEqual(self.transfer(qa,self.a,t),"verified")
        for name,body in ((aname,abody),(apending,apending_body)):
            target=self.root/("restore-"+name)
            receiver.restore("demo",name,target)
            self.assertEqual(verify(target),body)
        self.assertEqual(self.registry.appliance(),self.appliance)
        self.assertEqual([m["last_pending"] for m in self.registry.inventory()],[0,0])
        self.assertEqual([m["cursor"] for m in self.registry.inventory()],["a2","b1"])
        for path,body in ((self.root/"drive-a"/"view"/aname,abody),
                          (self.root/"drive-a"/"pending"/apending,apending_body),
                          (self.root/"drive-b"/"view"/bname,bbody)):
            self.assertEqual(verify(path),body)


if __name__=="__main__":
    unittest.main()
