"""One vehicle-like synthetic event, isolated ext4 fixture scan only."""
import hashlib,json,os,random,shutil,struct,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
if os.getuid()==0 or shutil.disk_usage(ROOT).free<6_000_000_000:
    raise RuntimeError("unprivileged disposable workspace with at least 6 GB free required")
sys.path.insert(0,str(ROOT/"src/pr50"))
from mvp import micam,manifest
from mvp.queue import Queue
with tempfile.TemporaryDirectory(dir=ROOT,prefix="scan47-") as d:
    root=Path(d); tiny=root/"tiny.mp4"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=black:s=160x120:r=10",
                    "-t","1","-c:v","mpeg4",str(tiny)],check=True)
    movie=tiny.read_bytes(); pos=0
    while pos<len(movie):
        n,tag=struct.unpack_from(">I4s",movie,pos)
        if tag==b"moov":
            assert pos+n==len(movie);prefix,index=movie[:pos],movie[pos:];break
        pos+=n
    else:raise RuntimeError("missing moov")
    profile=micam.Profile.load(ROOT/"src/pr50/contracts/examples/micam-candidate-profile.json")
    a=root/"view1"; folder=a/"MiCam/SentryClips/event"
    folder.mkdir(parents=True)
    each=375_000_000; rng=random.Random(47); block=rng.randbytes(4*1024*1024)
    pad=each-len(prefix)-len(index)-8
    for camera in profile.views:
        path=folder/f"2026-01-01_00-00-00_{camera}.mp4"
        with path.open("wb") as out:
            out.write(prefix+struct.pack(">I4s",pad+8,b"free"))
            remain=pad
            while remain:
                chunk=block[:min(len(block),remain)];out.write(chunk);remain-=len(chunk)
            out.write(index);out.flush();os.fsync(out.fileno())
        assert path.stat().st_size==each
    b=root/"view2"
    shutil.copytree(a,b)
    for p in b.rglob("*.mp4"):
        with p.open("rb") as f:os.fsync(f.fileno())
    # Each candidate scan independently hashes source files; spool verification
    # is counted separately. No changes to parser decisions or data.
    real_hash=manifest.hash_file
    real_probe=micam.probe_duration
    real_event_manifest=micam.event_manifest
    stats={}
    def measured_hash(path,kind):
        start=time.perf_counter(); digest=real_hash(path)
        stats[kind+"_hash_s"]+=time.perf_counter()-start
        stats[kind+"_hash_bytes"]+=path.stat().st_size
        return digest
    micam.hash_file=lambda p:measured_hash(p,"source")
    manifest.hash_file=lambda p:measured_hash(p,"spool")
    def measured_probe(path):
        start=time.perf_counter(); duration=real_probe(path)
        stats["probe_s"]+=time.perf_counter()-start
        stats["probe_calls"]+=1;return duration
    micam.event_manifest=lambda f,p:real_event_manifest(f,p,probe=measured_probe)
    q=Queue(root/"queue")
    reports=[]
    try:
        for label,view,snapshot in [("first_observation",a,"first"),("second_stage",b,"second"),
                                    ("already_staged_scan",a,"third"),("already_staged_scan",b,"fourth")]:
            stats=dict(source_hash_s=0.,source_hash_bytes=0,spool_hash_s=0.,spool_hash_bytes=0,
                       probe_s=0.,probe_calls=0)
            start=time.perf_counter()
            result=q.observe(view,snapshot,profile=profile)
            elapsed=time.perf_counter()-start
            reports.append(dict(label=label,elapsed_s=elapsed,result=result,**stats))
        assert reports[1]["result"]["staged"]==1
        assert all(r["source_hash_bytes"]==4*each for r in reports)
        assert all(r["probe_calls"]==4 for r in reports)
        assert q.status()["pending"]==1
        print(json.dumps({"scope":"isolated ext4 synthetic candidate, no USB/Btrfs/NAS","event_bytes":4*each,
                          "reports":reports},indent=2))
    finally:q.db.close()
