"""Reproducible transfer-path bench; isolated temporary storage, no real car/NAS."""
import contextlib
import hashlib
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from xiaomiauto_usb.daemon import SIGNALS
from xiaomiauto_usb.manifest import MAX_CHUNK, hash_file, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.worker import iteration
from sim.model import encode


def run(size_mib=100):
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        view=root/"view"
        event=view/"scale"
        event.mkdir(parents=True)
        clip=event/"clip.mp4"  # byte fixture, not playable footage
        h=hashlib.sha256()
        block=b"x"*1048576
        with clip.open("wb") as f:
            for _ in range(size_mib):
                f.write(block)
                h.update(block)
        body=encode({"version":1,"device":"demo","event":"scale","files":[{
            "name":"clip.mp4","bytes":clip.stat().st_size,"sha256":h.hexdigest()}]})
        (event/"manifest.json").write_bytes(body)
        q=Queue(root/"queue")
        q.observe(view,"one")
        assert q.observe(view,"two")["staged"]==1
        signals=dict.fromkeys(SIGNALS,True)
        stats={"starts":0,"hash_calls_on_sender":0,"hash_bytes_on_sender":0}
        @contextlib.contextmanager
        def connect():
            stats["starts"]+=1
            with local_transport(root/"nas") as t:
                yield t
        def count_hash(path):
            stats["hash_calls_on_sender"]+=1
            stats["hash_bytes_on_sender"]+=path.stat().st_size
            return hash_file(path)
        chunks=(size_mib*1048576 + MAX_CHUNK-1)//MAX_CHUNK
        batches=(chunks+15)//16
        def tick():
            return iteration(q,lambda:signals,lambda:contextlib.nullcontext(None),connect,
                             quota=size_mib*4*1048576,reserve=0,max_chunks=16)
        started=time.monotonic()
        with patch("xiaomiauto_usb.manifest.hash_file",side_effect=count_hash):
            for _ in range(batches+1):
                r=tick()
                if r["transfer"]=="verified":
                    break
            for _ in range(3):
                assert tick()["transfer"]=="idle"
        stats["seconds"]=round(time.monotonic()-started,3)
        stats["status"]=q.status()
        assert r["transfer"]=="verified"
        assert verify(root/"nas"/"archive"/"demo"/"scale")==body
        assert stats["starts"]==batches and stats["hash_bytes_on_sender"]==0
        q.db.close()
        return stats


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
