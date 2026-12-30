"""Matched synthetic media-probe reuse benchmark, not physical acceptance."""
import argparse
import json
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import tempfile
import time

from xiaomiauto_usb.micam import MediaProbeCache, Profile, event_manifest
from xiaomiauto_usb.timing import TickTiming


def compare(root, profile, *, size_mib=32, repeats=3):
    if not 1 <= size_mib <= 128 or not 1 <= repeats <= 8:
        raise ValueError("fixture bounds exceeded")
    root=Path(root)
    clip=root/"clip.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi",
                    "-i","testsrc2=size=160x120:rate=10","-t","1","-c:v","mpeg4",str(clip)],
                   check=True,timeout=30)
    padding=size_mib*1048576-clip.stat().st_size
    if padding<8:
        raise ValueError("fixture too small")
    with clip.open("ab") as out:
        out.write(struct.pack(">I4s", padding, b"free"))
        block=b"\0"*1048576
        remaining=padding-8
        while remaining:
            length=min(remaining,len(block))
            out.write(block[:length])
            remaining-=length
    views=[]
    for i in range(3):
        event=root/f"view-{i}"/"event-001"
        event.mkdir(parents=True)
        for camera in profile.views:
            shutil.copyfile(clip,event/f"2026-01-01_01-00-00_{camera}.mp4")
        for sidecar in profile.sidecars:
            (event/sidecar).write_text('{"synthetic":true}')
        views.append(event)
    reference=None
    trials={"control":[],"reuse":[]}
    for i in range(repeats):
        for mode in (("control","reuse") if i%2==0 else ("reuse","control")):
            cache=MediaProbeCache() if mode=="reuse" else None
            started=time.monotonic()
            probes=hits=hashed=0
            for n,view in enumerate(views,1):
                timing=TickTiming(n)
                body,_=event_manifest(view,profile,timing=timing,_probe_cache=cache)
                if reference is None:
                    reference=body
                if body!=reference:
                    raise ValueError("manifest mismatch")
                probes+=timing.phases.get("media_probe",{}).get("count",0)
                hits+=timing.counters.get("media_probe_reused",0)
                hashed+=timing.counters["source_hash_bytes"]
            trials[mode].append(dict(seconds=time.monotonic()-started,probe_count=probes,
                                     reused=hits,hashed_bytes=hashed))
    if len({r["hashed_bytes"] for runs in trials.values() for r in runs})!=1:
        raise ValueError("different source hash work")
    return {"evidence":"synthetic independent directory copies; no real mount/vehicle qualification",
            "trials":trials,
            "median_seconds":{m:statistics.median(r["seconds"] for r in runs) for m,runs in trials.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",default="contracts/examples/micam-candidate-profile.json")
    parser.add_argument("--size-mib",type=int,default=32)
    parser.add_argument("--repeats",type=int,default=3)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="media-probe-") as tmp:
        result=compare(tmp,Profile.load(args.profile),size_mib=args.size_mib,repeats=args.repeats)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
