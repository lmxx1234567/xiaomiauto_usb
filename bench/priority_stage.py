"""Matched immutable-view scheduler diagnostic; no hardware or NAS."""
import argparse
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import tempfile
import time

from xiaomiauto_usb.manifest import verify
from xiaomiauto_usb.micam import Profile, event_key, event_manifest
from xiaomiauto_usb.queue import Queue
from xiaomiauto_usb.timing import TickTiming


def compare(root, profile, old_events, repeats):
    clip=root/"clip.mp4"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
                    "testsrc2=size=1280x720:rate=30","-t","3","-c:v","mpeg4",
                    "-q:v","3",str(clip)],check=True)

    def add(view,name):
        event=view/profile.sentry_path/name
        event.mkdir(parents=True)
        for camera in profile.views:
            shutil.copyfile(clip,event/f"2026-01-01_00-00-00_{camera}.mp4")
        for sidecar in profile.sidecars:
            (event/sidecar).write_text('{"synthetic":true}')
        return event

    first,second,third,fourth=(root/f"view-{i}" for i in range(1,5))
    for i in range(old_events):
        add(first,f"old-{i:03}")
    shutil.copytree(first,second)
    shutil.copytree(second,third)
    add(third,"z-new")
    shutil.copytree(third,fourth)
    new=fourth/profile.sentry_path/"z-new"
    body,_=event_manifest(new,profile)
    key=event_key(new,profile)
    baseline=root/"baseline"
    queue=Queue(baseline)
    try:
        assert queue.observe(first,"one",profile=profile)["held"]==old_events
        assert queue.observe(second,"two",profile=profile)["staged"]==old_events
        assert queue.observe(third,"three",profile=profile)["held"]==1
    finally:
        queue.db.close()

    modes={"prepared":[],"priority":[]}
    for i in range(repeats):
        for mode in (("prepared","priority") if i%2==0 else ("priority","prepared")):
            destination=root/"trial"
            shutil.copytree(baseline,destination)
            queue=Queue(destination)
            try:
                timing=queue.timing=TickTiming(i+1)
                result=queue.observe(fourth,"four",profile=profile,_bench_before_apply=lambda:None,
                                     _priority_stage=mode=="priority")
                end=time.monotonic_ns()
                assert result==dict(staged=1,held=0,conflict=0)
                assert verify(queue.spool/profile.device/key)==body
                modes[mode].append(dict(stage_seconds=(timing.fields["stage_commit_mono_ns"]-
                                    timing.start_mono_ns)/1e9,
                                    scan_seconds=(end-timing.start_mono_ns)/1e9,
                                    source_hash_bytes=timing.counters["source_hash_bytes"],
                                    source_hash_count=timing.phases["candidate_hash"]["count"],
                                    media_probe_count=timing.phases["media_probe"]["count"]))
            finally:
                queue.db.close()
                shutil.rmtree(destination)
    for metric in ("source_hash_bytes","source_hash_count","media_probe_count"):
        assert len({row[metric] for rows in modes.values() for row in rows})==1
    return {"fixture_only":True,"old_events":old_events,"repeats":repeats,
            "clip_bytes":clip.stat().st_size,"trials":modes,
            "median":{mode:{metric:statistics.median(row[metric] for row in rows)
                           for metric in ("stage_seconds","scan_seconds")}
                      for mode,rows in modes.items()}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-events",type=int,default=8,choices=range(1,17))
    parser.add_argument("--repeats",type=int,default=3,choices=range(1,6))
    parser.add_argument("--work-dir",type=Path,default=Path("."))
    parser.add_argument("--profile",type=Path,default=Path("contracts/examples/micam-candidate-profile.json"))
    args=parser.parse_args()
    profile=Profile.load(args.profile)
    with tempfile.TemporaryDirectory(prefix="priority-stage-",dir=args.work_dir) as tmp:
        print(json.dumps(compare(Path(tmp),profile,args.old_events,args.repeats),indent=2))


if __name__=="__main__":
    main()
