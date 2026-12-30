"""Replay configurable, explicitly synthetic observations through real worker."""
import argparse
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from xiaomiauto_usb.manifest import MAX_CHUNK, digest, verify
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.signal_gate import SignalGate, Thresholds
from xiaomiauto_usb.worker import iteration
from sim.model import encode, manifest

ROOT=Path(__file__).resolve().parents[1]


def run(root, trace):
    root=Path(root)
    config=Thresholds(**trace["thresholds"])
    gate=SignalGate(config)
    queue=Queue(root/"queue")
    view=root/"view"
    event=view/"synthetic"
    event.mkdir(parents=True)
    data=b"X"*(MAX_CHUNK*3)
    body=encode(manifest("synthetic",{"front.mp4":data}))
    (event/"front.mp4").write_bytes(data)
    (event/"manifest.json").write_bytes(body)
    queue.observe(view,"one")
    assert queue.observe(view,"two")["staged"]==1
    out=[]
    starts=0
    @contextmanager
    def connect():
        nonlocal starts
        starts+=1
        with local_transport(root/"nas") as transport:
            yield transport
    try:
        for frame in trace["steps"]:
            if frame.get("restart"):
                gate=SignalGate(config)
                queue.db.close()
                queue=Queue(root/"queue")
            previous=starts
            sample=frame["sample"]
            current=gate.update(frame["at"],sample)
            result=iteration(queue,lambda:current,lambda:nullcontext(None),connect,
                             quota=100000000,reserve=0,max_chunks=4)
            usage=queue.status()["usage"]
            amount=usage[0]["payload_attempted"] if usage else 0
            row={"at":frame["at"],"mode":result["policy"]["mode"],"reason":result["policy"]["reason"],
                 "transfer":result["transfer"],"payload_total":amount,
                 "connections":starts-previous}
            assert all(row[k]==v for k,v in frame["expect"].items()), row
            if row["mode"]=="defer":
                assert row["connections"]==0
            out.append(row)
        restored=root/"restored"
        receipt=Receiver(root/"nas").restore("demo","synthetic",restored)
        assert receipt==digest(body) and verify(restored)==body
        assert (restored/"front.mp4").read_bytes()==data
        return {"scope":"synthetic thresholds and samples; no radio or vehicle control",
                "rows":out,"restored_bytes":len(data),"receipt":receipt}
    finally:
        queue.db.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace",nargs="?",type=Path,default=ROOT/"scenarios/signals.json")
    args=p.parse_args()
    with TemporaryDirectory() as root:
        print(json.dumps(run(root,json.loads(args.trace.read_text())),indent=2))
