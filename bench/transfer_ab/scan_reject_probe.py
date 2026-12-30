"""Disposable controlled profile of rejection work; no hardware or NAS."""
import argparse,json,os,random,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--baseline-source",type=Path,required=True)
p.add_argument("--candidate-source",type=Path,required=True)
p.add_argument("--work-dir",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
p.add_argument("--confirm-disposable",action="store_true",required=True)
a=p.parse_args()
old,new=(x.resolve(strict=True) for x in (a.baseline_source,a.candidate_source))
work=a.work_dir.resolve(strict=True)
if os.getuid()==0 or not work.is_dir() or shutil.disk_usage(work).free<3_000_000_000:
    raise RuntimeError("unprivileged disposable filesystem with at least 3 GB free required")
def package(source):
    for name in ("xiaomiauto_usb","mvp"):
        if (source/name/"micam.py").is_file():
            return name
    raise ValueError("missing parser package")
if a.out.exists():
    raise RuntimeError("new output required")
packages={source:package(source) for source in (old,new)}
script="""
import importlib,json,sys,time
from pathlib import Path
micam=importlib.import_module(sys.argv[3]+'.micam')
folder=Path(sys.argv[1]); profile=micam.Profile.load(sys.argv[2])
stats={"source_hash_bytes":0,"source_hash_s":0.,"hash_calls":0,"probe_s":0.,"probe_calls":0}
real_hash=micam.hash_file; real_probe=micam.probe_duration
def hashed(path):
    start=time.perf_counter(); result=real_hash(path)
    stats["source_hash_s"]+=time.perf_counter()-start
    stats["source_hash_bytes"]+=path.stat().st_size
    stats["hash_calls"]+=1;return result
def probed(path):
    start=time.perf_counter()
    try:return real_probe(path)
    finally:stats["probe_s"]+=time.perf_counter()-start;stats["probe_calls"]+=1
micam.hash_file=hashed
start=time.perf_counter()
try:
    body,obj=micam.event_manifest(folder,profile,probe=probed)
    result={"state":"accepted","manifest_sha256":micam.digest(body),"files":len(obj["files"])}
except ValueError as e:
    result={"state":"held","reason":str(e)}
print(json.dumps(stats|result|{"elapsed_s":time.perf_counter()-start}))
"""
with tempfile.TemporaryDirectory(dir=work,prefix="stage53-") as d:
    root=Path(d); tiny=root/"tiny.mp4"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=black:s=160x120:r=10",
                    "-t","1","-c:v","mpeg4",str(tiny)],check=True)
    movie=tiny.read_bytes();offset=0
    while offset<len(movie):
        n,tag=struct.unpack_from(">I4s",movie,offset)
        if tag==b"moov":
            assert offset+n==len(movie);prefix,index=movie[:offset],movie[offset:];break
        offset+=n
    else:raise RuntimeError("missing moov")
    complete=root/"complete"; partial=root/"partial"; missing=root/"missing"
    for folder in (complete,partial,missing):folder.mkdir()
    each=375_000_000;block=random.Random(47).randbytes(4*1024*1024)
    padding=each-len(prefix)-len(index)-8
    cameras=["Front","Back","LeftBack","RightBack"]
    for camera in cameras:
        name=f"2026-01-01_00-00-00_{camera}.mp4";p=complete/name
        with p.open("wb") as f:
            f.write(prefix+struct.pack(">I4s",padding+8,b"free"))
            remain=padding
            while remain:
                data=block[:min(remain,len(block))];f.write(data);remain-=len(data)
            f.write(index);f.flush();os.fsync(f.fileno())
        if camera!="RightBack":
            os.link(p,partial/name)
            os.link(p,missing/name)
        else:
            shutil.copyfile(p,partial/name)
            with (partial/name).open("r+b") as f:
                f.truncate(each-len(index));f.flush();os.fsync(f.fileno())
    results=[]
    for i in range(3):
        order=[("baseline",old),("early_reject",new)] if i%2==0 else [("early_reject",new),("baseline",old)]
        for case,folder in (("valid",complete),("unclosed_moov",partial),("missing_camera",missing)):
            for variant,source in order:
                r=subprocess.run([sys.executable,"-P","-c",script,str(folder),
                                  str(source/"contracts/examples/micam-candidate-profile.json"),packages[source]],
                                 cwd=root,env=os.environ|{"PYTHONPATH":str(source)},
                                 capture_output=True,text=True,check=True)
                row=json.loads(r.stdout)|{"round":i+1,"variant":variant,"case":case}
                results.append(row); print(json.dumps(row),flush=True)
    assert len({r["manifest_sha256"] for r in results if r["case"]=="valid"})==1
    assert all(r["state"]=="accepted" and r["source_hash_bytes"]==4*each and r["probe_calls"]==4
               for r in results if r["case"]=="valid")
    assert all(r["state"]=="held" for r in results if r["case"]!="valid")
    assert all(r["source_hash_bytes"]==0 for r in results if r["case"]!="valid" and r["variant"]=="early_reject")
    with a.out.open("x") as output:
        for row in results:
            output.write(json.dumps(row,separators=(",",":"))+"\n")
