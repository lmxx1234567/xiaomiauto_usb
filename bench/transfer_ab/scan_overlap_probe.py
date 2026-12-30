"""Measure one genuine immutable fixture scan and one real local upload tick.

No real mount, live recording, SSH, external receiver, or production mode.
Synthetic padded MP4 data is not a camera bitrate measurement.
"""
import argparse
import json
from pathlib import Path
import os
import random
import shutil
import statistics
import struct
import subprocess
import tempfile
import time

from bench.scan_overlap import fixture_pair
from xiaomiauto_usb.daemon import SIGNALS
from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.micam import Profile, event_manifest
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.receiver import Receiver
from sim.model import encode, manifest


def prepare_event(root, name, payload):
    folder=root/name
    folder.mkdir(parents=True)
    (folder/"front.mp4").write_bytes(payload)
    (folder/"manifest.json").write_bytes(encode(manifest(name,{"front.mp4":payload})))
    return folder


def trial(root, payload, candidate, profile, overlap, stage):
    queue=Queue(root/"queue")
    try:
        old=prepare_event(root/"old-first","old",payload)
        shutil.copytree(old.parent,root/"old-second")
        queue.observe(old.parent,"old1")
        queue.observe(root/"old-second","old2")
        if stage:
            queue.observe(candidate,"candidate1",profile=profile)
        snapshot=root/"inbox"/f"{1:020}"
        snapshot.mkdir(parents=True)
        shutil.copytree(candidate,snapshot/"view")
        (snapshot/"READY").touch()
        (snapshot/"FIXTURE").touch()
        before=time.monotonic_ns()
        result=fixture_pair(queue,root/"inbox",root/"receiver",
                            lambda:dict.fromkeys(SIGNALS,True),profile=profile,
                            quota=100_000_000,overlap=overlap)
        elapsed=(time.monotonic_ns()-before)/1e9
        s,u=result["scan_timing"],result["upload_timing"]
        overlap_s=max(0,min(s["end_mono_ns"],u["end_mono_ns"])-max(
            s["start_mono_ns"],u["start_mono_ns"]))/1e9
        archive=root/"restore"
        Receiver(root/"receiver").restore("demo","old",archive)
        assert verify(archive)==verify(old)
        summary=queue.status()
        assert summary["verified"]==1 and summary["pending"]==int(stage)
        assert result["capture"]==dict(staged=int(stage),held=int(not stage),conflict=0)
        body,obj=event_manifest(candidate/profile.sentry_path/"sample",profile)
        if stage:
            assert verify(queue.spool/obj["device"]/obj["event"])==body
        assert u["counters"]["verified_receipt_payload_bytes"]==len(payload)
        return {"mode":"overlap" if overlap else "serial","stage":stage,
                "elapsed_s":elapsed,"worker_window_overlap_s":overlap_s,
                "source_hash_bytes":s["counters"]["source_hash_bytes"],
                "verified_receipt_bytes":u["counters"]["verified_receipt_payload_bytes"],
                "scan":s["phases"],"upload":u["phases"],"restore_sha_match":True}
    finally:
        queue.db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--confirm-disposable",action="store_true",required=True)
    p.add_argument("--repeats",type=int,default=3,choices=range(1,6))
    a=p.parse_args()
    work=a.work_dir.resolve(strict=True)
    if (os.getuid()==0 or not work.is_dir() or a.out.exists() or
            shutil.disk_usage(work).free<2_000_000_000):
        p.error("unprivileged disposable directory, 2 GB free and new output required")
    profile=Profile.load(Path(__file__).resolve().parents[2]/
                         "contracts/examples/micam-candidate-profile.json")
    with tempfile.TemporaryDirectory(dir=work,prefix="p1-fixture-") as d:
        root=Path(d)
        tiny=root/"tiny.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                        "color=c=black:s=160x120:r=10","-t","1","-c:v","mpeg4",str(tiny)],
                       check=True)
        movie=tiny.read_bytes()
        offset=0
        while offset<len(movie):
            n,tag=struct.unpack_from(">I4s",movie,offset)
            if tag==b"moov":
                assert offset+n==len(movie)
                prefix,index=movie[:offset],movie[offset:]
                break
            offset+=n
        else:
            raise RuntimeError("missing moov")
        candidate=root/"candidate"
        source=candidate/profile.sentry_path/"sample"
        source.mkdir(parents=True)
        each=64*1024*1024
        block=random.Random(47).randbytes(4*1024*1024)
        padding=each-len(prefix)-len(index)-8
        for camera in profile.views:
            with (source/f"2026-01-01_00-00-00_{camera}.mp4").open("xb") as f:
                f.write(prefix+struct.pack(">I4s",padding+8,b"free"))
                remain=padding
                while remain:
                    data=block[:min(remain,len(block))]
                    f.write(data)
                    remain-=len(data)
                f.write(index)
                f.flush()
                os.fsync(f.fileno())
        rows=[]
        for stage in (False,True):
            for i in range(a.repeats):
                for overlap in ([False,True] if i%2==0 else [True,False]):
                    with tempfile.TemporaryDirectory(dir=root,prefix="trial-") as lab:
                        rows.append(trial(Path(lab),block,candidate,profile,overlap,stage))
                    print(json.dumps({k:v for k,v in rows[-1].items() if k not in ("scan","upload")}),flush=True)
        groups={}
        for stage in (False,True):
            for mode in ("serial","overlap"):
                subset=[r for r in rows if r["stage"]==stage and r["mode"]==mode]
                groups[f"{'stage' if stage else 'scan'}_{mode}"]={
                    "median_elapsed_s":statistics.median(r["elapsed_s"] for r in subset),
                    "median_worker_window_overlap_s":statistics.median(r["worker_window_overlap_s"] for r in subset)}
        with a.out.open("x") as f:
            json.dump({"scope":"disposable local fixture; not USB, CM4 or network",
                       "groups":groups,"trials":rows},f,indent=2)
        print(json.dumps(groups,indent=2))


if __name__=="__main__":
    main()
