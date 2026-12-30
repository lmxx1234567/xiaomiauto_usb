"""Exercise the host writer, candidate parser, queue, synthetic hotspot outage and restore.

This is a software-only fixture with two independent views, not a physical
snapshot or USB qualification. Only writes inside a new working directory.
"""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import shutil
import time

from bench.snapshot_fixture import publish
from bench.vehicle_host import simulate,verify_report
from xiaomiauto_usb.manifest import digest, hash_file, verify
from xiaomiauto_usb.micam import Profile
from xiaomiauto_usb.queue import Queue, local_transport
from xiaomiauto_usb.receiver import Receiver
from xiaomiauto_usb.worker import iteration


def replay(out):
    root=Path(out)
    root.mkdir()  # refuse a previous invocation
    capture=root/"xiaomiauto-host-fixture"
    inbox=root/"inbox"
    capture.mkdir()
    inbox.mkdir()
    profile=Profile.load(Path(__file__).resolve().parents[1]/"contracts/examples/micam-candidate-profile.json")
    queue=Queue(root/"queue")
    nas=root/"nas"
    signals=dict.fromkeys(("power","snapshot_safe","recording_headroom","thermal_headroom",
                          "hotspot","internet","nas","quota"),True)
    expected={}
    latency=[]
    transfers=[]
    trace=[]
    seq=0
    partial_events=0
    rotated=0
    def tick(snapshot=None, **options):
        result=iteration(queue,lambda:signals,lambda:nullcontext(snapshot),
                         lambda:local_transport(nas),quota=50_000_000,reserve=0,profile=profile,
                         **options)
        transfers.append(result["transfer"])
        return result

    def receive(row):
        nonlocal seq,partial_events,rotated
        trace.append(row)
        if row["kind"]=="event_start":
            signals["hotspot"]=row["synthetic_hotspot_available"]
        if row["kind"]=="retention_rotated":
            rotated+=1
        if row["kind"] not in ("event_closed","event_partial"):
            return
        if row["category"]=="SentryClips":
            key="micam-"+digest((profile.sentry_path+"/"+row["event"]).encode())[:32]
            if row["kind"]=="event_closed":
                expected[key]=row["inventory"]
            else:
                partial_events+=1
        close=time.monotonic()
        for _ in range(2):
            seq+=1
            num=f"{seq:020d}"
            path=publish(capture,inbox,num)
            result=tick((path/"view",num),max_chunks=1)
            # Fixture views only. Real snapshot release has additional gates.
            shutil.rmtree(path)
        if row["category"]=="SentryClips" and row["kind"]=="event_closed":
            if not result["capture"]["staged"]==1:
                raise ValueError(f"closed candidate did not stage: {result}")
            latency.append(time.monotonic()-close)
        if row["kind"]=="event_partial" and result["capture"]["staged"]:
            raise ValueError("partial candidate unexpectedly staged")

    try:
        simulate(capture,fixture=True,views=profile.views,
                 categories=("RecentClips","Savedclips","SentryClips","SentryClips","SentryClips","SentryClips"),
                 rate=.12,seconds=1,events=6,segments=1,retention=1,close_delay=.01,
                 incomplete_every=4,reserve_mib=64,max_total_mib=8,emit=receive)
        # Force application-level path interruption/return; do not change host networks.
        signals["hotspot"]=False
        tick()
        signals["hotspot"]=True
        for _ in range(100):
            if queue.status()["pending"]==0:
                break
            tick(max_chunks=1)
        if queue.status()["pending"]!=0 or queue.status()["verified"]!=len(expected):
            raise ValueError("did not recover all complete expected events")
        if "hold_hotspot" not in transfers:
            raise ValueError("outage not exercised")
        archived=nas/"archive"/profile.device
        if set(p.name for p in archived.iterdir())!=set(expected):
            raise ValueError("archive differs from independently reported closed sentry inventory")
        restored_files=0
        for event,files in expected.items():
            target=root/"restored"/event
            target.parent.mkdir(exist_ok=True)
            Receiver(nas).restore(profile.device,event,target)
            verify(target)
            for name,observation in files.items():
                path=target/name
                if path.stat().st_size!=observation["bytes"] or hash_file(path)!=observation["sha256"]:
                    raise ValueError("byte mismatch against host inventory")
                restored_files+=1
        if partial_events!=1 or rotated<1 or len(expected)!=3:
            raise ValueError("test scenario missed intended cases")
        (root/"trace.jsonl").write_text("\n".join(json.dumps(x,sort_keys=True) for x in trace)+"\n")
        retained=verify_report(capture,root/"trace.jsonl",fixture=True)
        return {"retained_source_readback":retained,"evidence":"local disposable fixture; no physical USB, no real NAS/vehicle",
                "complete_sentry_events":len(expected),"partial_sentry_events_held":partial_events,
                "source_rotated_events":rotated,"restored_files":restored_files,
                "maximum_fixture_queue_entry_seconds":max(latency),
                "transfer_ticks":transfers,"queue":queue.status()}
    finally:
        queue.db.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    print(json.dumps(replay(p.parse_args().out),sort_keys=True))
