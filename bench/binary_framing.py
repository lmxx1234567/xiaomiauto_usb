"""Measurement-only Base64 vs binary framing over the same transport.

Local subprocess mode is a codec/durability diagnostic; the isolated
OpenSSH CI harness calls compare() with the same pinned SSH configuration.
No network listener, account pairing or vehicle qualification is provided.
"""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import time

from xiaomiauto_usb.framing import serve_binary
from xiaomiauto_usb.manifest import LARGE_CHUNK, hash_file, verify
from xiaomiauto_usb.queue import ProcessTransport, Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.session import ReusableSession
from xiaomiauto_usb.timing import TickTiming


def binary_local_transport(root, *, large_chunks=False, wide_binary=False):
    args=[sys.executable,"-P","-m","bench.binary_framing","serve",str(root)]
    if large_chunks:
        args.append("--large-chunks")
    if wide_binary:
        args.append("--wide-binary")
    return ProcessTransport(args,env=os.environ|{"PYTHONPATH":str(Path(__file__).resolve().parents[1])},wide_binary=wide_binary)


def fixture(root, size_mib):
    view=root/"view"
    event=view/"transfer"
    event.mkdir(parents=True)
    # Exact deterministic, nontrivial synthetic bytes. No real video data.
    block=hashlib.shake_256(b"binary framing fixture").digest(1048576)
    sizes=(size_mib*1048576//2+17,size_mib*1048576//2-17)
    files=[]
    for name,size in zip(("front.mp4","rear.mp4"),sizes):
        path=event/name
        with path.open("wb") as out:
            remaining=size
            while remaining:
                data=block[:min(len(block),remaining)]
                out.write(data)
                remaining-=len(data)
        files.append({"name":name,"bytes":size,"sha256":hash_file(path)})
    body=json.dumps({"version":1,"device":"demo","event":"transfer","files":files},
                    separators=(",",":"),sort_keys=True).encode()
    (event/"manifest.json").write_bytes(body)
    return view,body


def compare(root, connect_for, *, size_mib=32, repeats=3, transport="local subprocess", wide=False,
            status_reuse=False):
    """connect_for(mode, isolated_destination) returns a matched session factory."""
    view,body=fixture(root,size_mib)
    baseline=root/"baseline"
    queue=Queue(baseline)
    try:
        assert queue.observe(view,"one")["held"]==1
        assert queue.observe(view,"two")["staged"]==1
    finally:
        queue.db.close()
    if wide and status_reuse:
        raise ValueError("choose one comparison")
    modes=("control","reuse") if status_reuse else ("binary","wide") if wide else ("base64","binary")
    results={mode:[] for mode in modes}
    expected=size_mib*1048576
    for i in range(repeats):
        for mode in (modes if i%2==0 else modes[::-1]):
            trial=root/f"{mode}-{i}"
            trial.mkdir()
            destination=trial/"nas"
            shutil.copytree(baseline,trial/"queue")
            q=Queue(trial/"queue")
            connect=connect_for("wide" if status_reuse else mode,destination)
            starts=0
            def counted_connect():
                nonlocal starts
                starts+=1
                return connect()
            session=ReusableSession(counted_connect,reuse_status=mode=="reuse")
            phases=collections.Counter()
            counters=collections.Counter()
            phase_counts=collections.Counter()
            start=time.monotonic()
            cpu=time.process_time()
            try:
                for tick in range(size_mib//4+4):
                    timing=q.timing=TickTiming(tick+1)
                    with session() as t:
                        result=q.transfer(t,quota=expected*4,allow=True,large_chunks=True,
                                          binary_frames=mode!="base64",wide_binary=mode=="wide" or status_reuse,
                                          permit=(lambda:"ready") if status_reuse else None)
                    phases.update({k:v["ns"]/1e9 for k,v in timing.phases.items()})
                    phase_counts.update({k:v["count"] for k,v in timing.phases.items()})
                    counters.update(timing.counters)
                    if result=="verified":
                        break
                    assert result=="partial",result
                else:
                    raise AssertionError("transfer did not complete")
                session.close()
                elapsed=time.monotonic()-start
                sender_cpu=time.process_time()-cpu
                status=q.status()
                assert status["verified"]==1 and status["pending"]==0
                assert starts==1, "expected one matched transport session"
                usage=status["usage"][0]
                assert usage["payload_attempted"]==expected
                assert counters["put_ack_payload_bytes"]==expected
                assert counters["verified_receipt_payload_bytes"]==expected
                assert usage["framed_request_bytes"]==counters["charged_frame_bytes"]
                assert usage["reserved_bytes"]==usage["framed_request_bytes"]+4096*phase_counts["request"]
                restored=trial/"restored"
                Receiver(destination).restore("demo","transfer",restored)
                assert verify(restored)==body
                results[mode].append({"seconds":elapsed,"sender_cpu_seconds":sender_cpu,
                    "verified_MB_s":expected/elapsed/1e6,"sessions":starts,"ticks":tick+1,
                    "payload_bytes":expected,"framed_request_bytes":usage["framed_request_bytes"],
                    "reserved_bytes":usage["reserved_bytes"],
                    "request_count":phase_counts["request"],
                    "put_count":phase_counts["request_put"],
                    "status_count":phase_counts["request_status"],
                    "status_reused":counters["status_reused"],
                    "status_s":phases["request_status"],
                    "payload_encode_s":phases["payload_encode"],
                    "request_prepare_s":phases["request_prepare"],
                    "precharge_s":phases["precharge_commit"],
                    "request_s":phases["request"]})
            finally:
                session.close()
                q.db.close()
            # Only the uniquely created disposable trial is removed after SHA proof.
            shutil.rmtree(trial)
    metrics=("payload_bytes","ticks") if wide else (("payload_bytes","put_count","ticks") if status_reuse
              else ("payload_bytes","put_count","request_count","ticks"))
    for metric in metrics:
        assert len({r[metric] for rows in results.values() for r in rows})==1,metric
    if status_reuse:
        for control,reused in zip(results["control"],results["reuse"]):
            assert control["status_count"]==control["ticks"] and reused["status_count"]==1
            assert reused["status_reused"]==reused["ticks"]-1
            assert control["request_count"]-reused["request_count"]==reused["status_reused"]
    return {"fixture_only":True,"transport":transport,"size_mib":size_mib,"repeats":repeats,
            "trials":results,"median":{mode:{metric:statistics.median(r[metric] for r in rows)
                for metric in rows[0]} for mode,rows in results.items()}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="command",required=True)
    s=commands.add_parser("serve",help="explicit binary receiver for the isolated experiment")
    s.add_argument("root")
    s.add_argument("--large-chunks",action="store_true")
    s.add_argument("--wide-binary",action="store_true")
    s=commands.add_parser("compare")
    s.add_argument("--size-mib",type=int,choices=range(4,129),default=32)
    s.add_argument("--repeats",type=int,choices=range(1,6),default=3)
    s.add_argument("--work-dir",type=Path,default=Path("."))
    modes=s.add_mutually_exclusive_group()
    modes.add_argument("--wide",action="store_true",help="compare binary 1 MiB to 4 MiB within identical tick budget")
    modes.add_argument("--status-reuse",action="store_true",help="compare adjacent status reuse at identical 4 MiB width")
    a=p.parse_args()
    if a.command=="serve":
        serve_binary(a.root,large_chunks=a.large_chunks,wide_binary=a.wide_binary)
    else:
        with tempfile.TemporaryDirectory(dir=a.work_dir,prefix="binary-framing-") as tmp:
            def connect_for(mode,target):
                if mode=="base64":
                    return lambda:local_transport(target,large_chunks=True)
                return lambda:binary_local_transport(target,large_chunks=True,wide_binary=mode=="wide")
            print(json.dumps(compare(Path(tmp),connect_for,size_mib=a.size_mib,repeats=a.repeats,
                                     wide=a.wide,status_reuse=a.status_reuse),indent=2))


if __name__=="__main__":
    main()
