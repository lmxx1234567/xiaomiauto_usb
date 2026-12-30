"""Real ENOSPC recovery on an empty, bounded, disposable tmpfs (CI only)."""
import errno
import json
import os
from pathlib import Path
import subprocess
import tempfile

from xiaomiauto_usb.manifest import digest, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from sim.model import encode, manifest


def run(mount):
    mount = Path(mount).resolve(strict=True)
    if (os.environ.get("GITHUB_ACTIONS") != "true" or
            os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted" or
            not mount.name.startswith("xiaomiauto-ci-nas-full.") or any(mount.iterdir())):
        raise ValueError("requires new empty CI-owned mount")
    info = subprocess.check_output(["findmnt","-n","-M",str(mount),"-o","FSTYPE"],text=True).strip()
    stats = os.statvfs(mount)
    if info != "tmpfs" or not 4*1024**2 <= stats.f_blocks*stats.f_frsize <= 16*1024**2:
        raise ValueError("requires exact bounded tmpfs")
    nas = mount/"nas"
    with tempfile.TemporaryDirectory(prefix="xiaom-queue-full-") as temp:
        work = Path(temp)
        q = Queue(work/"queue")
        expected = {}
        def stage(name):
            view = work/("view-"+name)
            event = view/name
            event.mkdir(parents=True)
            files = {"front.mp4":b"a"*400000,"rear.mp4":b"b"*370000}
            body = encode(manifest(name,files))
            for fname,data in files.items():
                (event/fname).write_bytes(data)
            (event/"manifest.json").write_bytes(body)
            expected[name] = body
            q.observe(view,name+"-1")
            assert q.observe(view,name+"-2")["staged"] == 1
        def transfer(**kwargs):
            with local_transport(nas) as t:
                return q.transfer(t,allow=True,quota=100000000,**kwargs)
        try:
            stage("prior")
            assert transfer()=="verified"
            stage("new")
            assert transfer(payload_limit=128)=="partial"
            part = nas/"staging"/"demo"/"new"/"front.mp4"
            assert part.stat().st_size==128
            filler = mount/"owned-filler"
            left = stats.f_blocks*stats.f_frsize + 65536  # hard bound
            full = False
            written = 0
            with filler.open("xb",buffering=0) as f:
                while left>0:
                    try:
                        count=f.write(b"x"*min(65536,left))
                        if not count:
                            raise RuntimeError("zero write")
                        written += count
                        left -= count
                    except OSError as exc:
                        if exc.errno != errno.ENOSPC:
                            raise
                        full=True
                        break
                os.fsync(f.fileno())
            assert full and written>0
            result=transfer()
            assert result=="full",result
            assert q.status()["pending"]==1
            assert not (nas/"archive"/"demo"/"new").exists()
            assert verify(nas/"archive"/"demo"/"prior")==expected["prior"]
            after=part.stat().st_size
            filler.unlink()
            assert transfer()=="verified"
            assert q.status()["pending"]==0 and q.status()["verified"]==2
            restores={}
            for event,body in expected.items():
                target=work/("restored-"+event)
                restores[event]=Receiver(nas).restore("demo",event,target)
                assert restores[event]==digest(body) and verify(target)==body
            return {"full_state":result,"filler_bytes":written,"before_offset":128,
                    "after_failed_write_offset":after,"restored":restores,"queue":q.status(),
                    "scope":"actual isolated tmpfs ENOSPC; no production NAS"}
        finally:
            q.db.close()


if __name__=="__main__":
    import sys
    print(json.dumps(run(sys.argv[1]),indent=2))
