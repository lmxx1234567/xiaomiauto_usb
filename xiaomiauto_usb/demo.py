"""End-to-end synthetic MiCam demo: snapshots, offline stage, retry, restore."""
import argparse
import json
import shutil
import subprocess
from contextlib import nullcontext
from pathlib import Path

from .manifest import verify
from .micam import Profile, event_manifest
from .queue import Queue, local_transport
from .receiver import Receiver
from .worker import iteration


def run(out):
    out=Path(out)
    out.mkdir(parents=True)  # deliberately reject a previously used path
    profile=Profile.load(Path(__file__).resolve().parents[1]/"contracts/examples/micam-candidate-profile.json")
    view=out/"snapshot-one"
    event=view/profile.sentry_path/"day-001-event-001"
    event.mkdir(parents=True)
    clip=out/"fixture.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi","-i",
                    "testsrc2=size=160x120:rate=10","-t","1","-c:v","mpeg4",str(clip)],
                   check=True)
    for segment in ("2026-01-01_01-00-00","2026-01-01_01-01-00"):
        for camera in profile.views:
            shutil.copyfile(clip,event/f"{segment}_{camera}.mp4")
    (event/"loc.json").write_text('{"synthetic":true}')
    body,manifest=event_manifest(event,profile)
    view2=out/"snapshot-two"
    shutil.copytree(view,view2)
    queue=Queue(out/"queue")
    nas=out/"nas"
    signals=dict.fromkeys(("power","snapshot_safe","recording_headroom","thermal_headroom",
                           "hotspot","internet","nas","quota"),True)
    signals["hotspot"]=False
    def connect(): return local_transport(nas)
    opts=dict(quota=10000000,reserve=0,profile=profile)
    first=iteration(queue,lambda:signals,lambda:nullcontext((view,"one")),connect,**opts)
    second=iteration(queue,lambda:signals,lambda:nullcontext((view2,"two")),connect,**opts)
    assert first["capture"]["held"]==1 and second["capture"]["staged"]==1
    assert second["transfer"]=="hold_hotspot"
    # Simulate source overwrite by deleting only these disposable fixture views.
    shutil.rmtree(view)
    shutil.rmtree(view2)
    signals["hotspot"]=True
    results=[]
    for _ in range(20):
        result=iteration(queue,lambda:signals,lambda:nullcontext(None),connect,max_chunks=1,**opts)
        results.append(result["transfer"])
        if result["transfer"]=="verified":
            break
    if results[-1]!="verified":
        raise RuntimeError("candidate not archived")
    target=out/"restored"
    receipt=Receiver(nas).restore(manifest["device"],manifest["event"],target)
    assert verify(target)==body
    return {"evidence":"synthetic candidate profile; no vehicle connected",
            "first":first,"second":second,"transfer_ticks":results,
            "restored_files":len(manifest["files"]),"receipt":receipt,"queue":queue.status()}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True)
    print(json.dumps(run(parser.parse_args().out),indent=2))
