"""File-only host benchmark on the deliberately exported bench USB volume.

Uses fio's unaveraged completion log, never a raw block device. No mount, USB
binding or formatting changes. A short fixture run cannot qualify T02.
"""
import argparse
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import tempfile
import time

from xiaomiauto_usb.snapshot_mount import unescape
from xiaomiauto_usb.identity import PRODUCT_NAME

MIB=1024*1024
BENCH_USB=("1d6b","0104","bench-only",PRODUCT_NAME)


def usb_identity(block_path):
    path=Path(block_path).resolve(strict=True)
    for ancestor in (path,*path.parents):
        try:
            identity=tuple((ancestor/name).read_text().strip() for name in
                           ("idVendor","idProduct","serial","product"))
        except OSError:
            continue
        if identity!=BENCH_USB:
            raise ValueError("not the dedicated bench gadget")
        speed=float((ancestor/"speed").read_text().strip())
        if not math.isfinite(speed) or speed<=0:
            raise ValueError("invalid negotiated speed")
        return {"speed_mbps":speed,"usb_path":ancestor}
    raise ValueError("USB bench device not found")


def verify_usb_mount(root,fd):
    """Confirm exact exFAT mount and physical/virtual dedicated USB identity."""
    root=Path(root).resolve(strict=True)
    dev=os.fstat(fd).st_dev
    prefix=f"{os.major(dev)}:{os.minor(dev)}"
    ids=[line.split()[1] for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
         if line.startswith("mnt_id:")]
    if len(ids)!=1:
        raise ValueError("missing host mount ID")
    for entry in Path("/proc/self/mountinfo").read_text().splitlines():
        left,right=entry.split(" - ",1)
        fields,fs=left.split(),right.split()
        if fields[0]!=ids[0]:
            continue
        if (fields[2]!=prefix or unescape(fields[3])!="/" or
            unescape(fields[4])!=str(root) or fs[0]!="exfat" or
            "rw" not in fields[5].split(",")):
            raise ValueError("not the exact writable exFAT mount")
        block=Path("/sys/dev/block")/prefix
        found=usb_identity(block)
        label=subprocess.run(["blkid","-s","LABEL","-o","value",fs[1]],
                             capture_output=True,text=True,check=True).stdout.strip()
        if label!="XIAOMBENCH":
            raise ValueError("not the disposable filesystem label")
        return ids[0],prefix,found["speed_mbps"]
    raise ValueError("not an exact mountpoint")


def completed_seconds(lines,runtime_ms,direction,expected_bytes):
    """Aggregate exact per-completion bytes in complete one-second bins."""
    if runtime_ms<=0 or direction not in (0,1):
        raise ValueError("invalid run")
    bins=[0]*(runtime_ms//1000)
    total=0
    previous=-1
    for line in lines:
        t,count,rw,size=map(int,line.split(",")[:4])
        if t<previous or t<0 or t>runtime_ms+1000 or count!=1 or rw!=direction or size<=0:
            raise ValueError("unexpected completion log")
        previous=t
        total+=size
        if t//1000<len(bins):
            bins[t//1000]+=size
    if total!=expected_bytes:
        raise ValueError("completion log byte count differs from fio")
    return bins


def rolling_minimum(bins,seconds=60):
    if seconds<=0 or any(x<0 for x in bins):
        raise ValueError("invalid bandwidth samples")
    if len(bins)<seconds:
        return None
    window=sum(bins[:seconds])
    minimum=window
    for i in range(seconds,len(bins)):
        window+=bins[i]-bins[i-seconds]
        minimum=min(minimum,window)
    return minimum/seconds/1_000_000


def fio_phase(exe,work_fd,logdir,direction,size_mib,runtime):
    prefix=Path(logdir)/direction
    argv=[exe,"--name="+direction,"--filename=/proc/self/fd/"+str(work_fd)+"/bench.dat",
          "--rw="+direction,"--bs=1M","--ioengine=psync","--iodepth=1","--direct=1",
          "--allow_file_create=0","--fallocate=none","--unlink=0","--size="+str(size_mib)+"M",
          "--time_based=1","--runtime="+str(runtime),"--numjobs=1","--output-format=json",
          "--write_iops_log="+str(prefix),"--log_avg_msec=0","--log_entries=200000",
          "--refill_buffers=1","--fsync_on_close=1"]
    result=subprocess.run(argv,pass_fds=(work_fd,),check=True,capture_output=True,text=True,
                          timeout=runtime+120)
    jobs=json.loads(result.stdout)["jobs"]
    if len(jobs)!=1 or jobs[0]["error"]!=0:
        raise RuntimeError("fio failed")
    metrics=jobs[0][direction]
    elapsed=int(metrics["runtime"])
    amount=int(metrics["io_bytes"])
    logs=list(Path(logdir).glob(direction+"_iops.*.log"))
    if len(logs)!=1 or amount<=0 or elapsed<runtime*1000-1000:
        raise ValueError("missing or premature fio run")
    with logs[0].open() as stream:
        bins=completed_seconds(stream,elapsed,0 if direction=="read" else 1,amount)
    return {"bytes":amount,"elapsed_ms":elapsed,"average_MB_s":amount/elapsed/1000,
            "one_second_bytes":bins,"minimum_rolling_60s_MB_s":rolling_minimum(bins),
            "complete_60s_windows":max(0,len(bins)-59)}


def flush_sample(fd,size_mib,count):
    durations=[]
    payload=os.urandom(MIB)
    for i in range(count):
        pos=(i%size_mib)*MIB
        if os.pwrite(fd,payload,pos)!=MIB:
            raise OSError("short fixture write")
        start=time.monotonic_ns()
        os.fsync(fd)
        durations.append((time.monotonic_ns()-start)/1_000_000)
    if os.pread(fd,MIB,pos)!=payload:
        raise OSError("flush sample readback differs")
    ordered=sorted(durations)
    return {"method":"buffered 1 MiB write then fsync; readback checked",
            "samples":count,"p99_ms":ordered[math.ceil(count*.99)-1],"max_ms":ordered[-1]}


def benchmark(root,*,fixture,size_mib,runtime,flush_count,reserve_mib):
    root=Path(root)
    if (root.is_symlink() or not root.is_dir() or not 128<=size_mib<=1048576 or
        not 3<=runtime<=1800 or not 1<=flush_count<=1000 or reserve_mib<64):
        raise ValueError("invalid disposable benchmark limits")
    root=root.resolve(strict=True)
    if fixture and (root.name!="xiaomiauto-bench-fixture" or any(root.iterdir())):
        raise ValueError("fixture mode requires a new empty xiaomiauto-bench-fixture directory")
    exe=shutil.which("fio")
    if not exe or not subprocess.run([exe,"--version"],check=True,capture_output=True,text=True).stdout.startswith("fio-"):
        raise RuntimeError("Linux fio test tool required")
    root_fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    work_fd=file_fd=None
    name=None
    try:
        identity=None if fixture else verify_usb_mount(root,root_fd)
        usage=os.fstatvfs(root_fd)
        if usage.f_bavail*usage.f_frsize < (size_mib+reserve_mib)*MIB:
            raise ValueError("insufficient disposable space and reserve")
        # One exclusive child directory, pinned by descriptor. Never remove
        # another file or open a raw device. Fio uses inherited dir-fd paths.
        candidate=".xiaomiauto-host-"+secrets.token_hex(12)
        os.mkdir(candidate,mode=0o700,dir_fd=root_fd)
        name=candidate
        work_fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root_fd)
        file_fd=os.open("bench.dat",os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600,dir_fd=work_fd)
        os.ftruncate(file_fd,size_mib*MIB)
        if not stat.S_ISREG(os.fstat(file_fd).st_mode):
            raise OSError("not regular disposable file")
        def guard():
            if not fixture and verify_usb_mount(root,root_fd)!=identity:
                raise ValueError("host USB identity changed")
        with tempfile.TemporaryDirectory(prefix="xiaomiauto-bench-logs-") as logs:
            guard()
            write=fio_phase(exe,work_fd,logs,"write",size_mib,runtime)
            if write["bytes"]<size_mib*MIB:
                raise ValueError("write did not cover full file; adjust size/runtime before read")
            guard()
            read=fio_phase(exe,work_fd,logs,"read",size_mib,runtime)
            guard()
            flush=flush_sample(file_fd,size_mib,flush_count)
            guard()
        return {"evidence":"local file fixture only" if fixture else "dedicated USB bench; identify virtual versus physical separately",
                "physical_qualification":False,"negotiated_mbps":None if fixture else identity[2],
                "file_bytes":size_mib*MIB,"reserve_bytes":reserve_mib*MIB,
                "write":write,"read":read,"flush":flush}
    finally:
        if file_fd is not None:
            os.close(file_fd)
        if work_fd is not None:
            try:
                os.unlink("bench.dat",dir_fd=work_fd)
            except FileNotFoundError:
                pass
            os.close(work_fd)
        if name is not None:
            os.rmdir(name,dir_fd=root_fd)
        os.close(root_fd)


def main():
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--mount",type=Path)
    g.add_argument("--fixture-dir",type=Path)
    p.add_argument("--confirm-disposable",action="store_true",required=True)
    p.add_argument("--size-mib",type=int,default=4096)
    p.add_argument("--runtime",type=int,default=120)
    p.add_argument("--flush-count",type=int,default=100)
    p.add_argument("--reserve-mib",type=int,default=1024)
    a=p.parse_args()
    print(json.dumps(benchmark(a.mount or a.fixture_dir,fixture=a.fixture_dir is not None,
          size_mib=a.size_mib,runtime=a.runtime,flush_count=a.flush_count,reserve_mib=a.reserve_mib),indent=2))


if __name__=="__main__":
    main()
