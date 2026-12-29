"""Benchmark actual Queue/daemon from selected source over restricted SSH."""
import base64
import contextlib
import hashlib
import inspect
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

source,trial,view,known,identity,port,user,phase,bg_rate=sys.argv[1:]
sys.path.insert(0,source)
from mvp import daemon,queue,receiver
trial,view=Path(trial),Path(view)
bg_rate=float(bg_rate)
body=(view/"sample/manifest.json").read_bytes()
expected=json.loads(body)
payload_bytes=sum(f["bytes"] for f in expected["files"])
stats={"sqlite_commit_s":0.,"sqlite_commit_count":0,
       "status_s":0.,"status_count":0,"put_s":0.,"put_count":0,
       "commit_s":0.,"commit_count":0,"first_status_s":0.,"first_status_count":0,
       "ssh_sessions":0,"attempted_bytes":0,"acknowledged_bytes":0,"framed_bytes":0,
       "request_s":0.}
real_connect=sqlite3.connect
class TimedConnection(sqlite3.Connection):
    def commit(self):
        start=time.perf_counter()
        try:
            return super().commit()
        finally:
            stats["sqlite_commit_s"]+=time.perf_counter()-start
            stats["sqlite_commit_count"]+=1
sqlite3.connect=lambda *args,**kw: real_connect(*args,**(kw|{"factory":TimedConnection}))
q=queue.Queue(trial/"queue")
inbox=trial/"inbox"
inbox.mkdir()
stage_start=time.perf_counter()
q.observe(view,"one")
assert q.observe(view,"two")["staged"]==1
stage_seconds=time.perf_counter()-stage_start
stage_sql_s,stage_commits=stats["sqlite_commit_s"],stats["sqlite_commit_count"]
stats["sqlite_commit_s"]=0.
stats["sqlite_commit_count"]=0

@contextlib.contextmanager
def connect():
    stats["ssh_sessions"]+=1
    with queue.ssh_transport("127.0.0.1",known,identity,user,int(port)) as real:
        class Count:
            first=True
            def request(self,frame):
                req=json.loads(frame)
                op=req["op"]
                stats["framed_bytes"]+=len(frame)
                size=(len(req["data"])*3//4-len(req["data"])+len(req["data"].rstrip("="))
                      if op=="put" else 0)
                stats["attempted_bytes"]+=size
                start=time.perf_counter()
                reply=real.request(frame)
                elapsed=time.perf_counter()-start
                stats["request_s"]+=elapsed
                stats[op+"_s"]+=elapsed
                stats[op+"_count"]+=1
                if self.first:
                    assert op=="status"
                    stats["first_status_s"]+=elapsed
                    stats["first_status_count"]+=1
                    self.first=False
                if op=="put":
                    assert reply=={"state":"offset","offset":req["offset"]+size}
                    stats["acknowledged_bytes"]+=size
                return reply
        yield Count()

# Equal independent paced write pressure, not an actual gadget/snapshot. Write
# to a bounded preallocated file on the same ext4 filesystem only.
stop=threading.Event()
bg={"bytes":0,"seconds":0.,"sync_s":0.,"sync_count":0}
def writer():
    if not bg_rate:
        return
    path=trial/"background.bin"
    block=bytes.fromhex("64")*(1024*1024)
    fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
    os.posix_fallocate(fd,0,64*len(block))
    ready.set()
    go.wait()
    started=time.perf_counter()
    last=started
    try:
        while not stop.is_set():
            off=bg["bytes"]%(64*len(block))
            n=os.pwrite(fd,block,off)
            if n!=len(block): raise RuntimeError("short background write")
            bg["bytes"]+=n
            now=time.perf_counter()
            if now-last>=1:
                t=time.perf_counter(); os.fsync(fd); bg["sync_s"]+=time.perf_counter()-t
                bg["sync_count"]+=1;last=time.perf_counter()
            target=started+bg["bytes"]/(bg_rate*1e6)
            stop.wait(max(0,target-time.perf_counter()))
    finally:
        t=time.perf_counter();os.fsync(fd);bg["sync_s"]+=time.perf_counter()-t
        bg["sync_count"]+=1;os.close(fd)
        bg["seconds"]=time.perf_counter()-started

ready,go=threading.Event(),threading.Event()
def checked_writer():
    try:
        writer()
    except BaseException as exc:
        bg["error"]=type(exc).__name__
        ready.set()
thread=threading.Thread(target=checked_writer)
if bg_rate:
    thread.start()
    if not ready.wait(10) or "error" in bg: raise RuntimeError("background worker did not initialize")
log=io.StringIO()
kwargs={}
sig=inspect.signature(daemon.run)
if "reuse_ssh" in sig.parameters:
    kwargs["reuse_ssh"]=True
if phase=="pr50":
    kwargs["large_chunks"]=True
ticks=math.ceil(payload_bytes/(16*256*1024))
try:
    start=time.perf_counter(); go.set()
    with contextlib.redirect_stdout(log):
        daemon.run(q,daemon.Inbox(q,inbox,kind="fixture"),
                   lambda:dict.fromkeys(daemon.SIGNALS,True),connect,
                   profile=None,quota=payload_bytes*4,reserve=0,poll=.001,iterations=ticks,
                   **kwargs)
    elapsed=time.perf_counter()-start
finally:
    stop.set()
    if bg_rate:
        thread.join(10)
        if thread.is_alive() or "error" in bg: raise RuntimeError("background worker failed")
# Snapshot read/SQLite status and restore are deliberately outside the timing.
run_stats=stats.copy()
status=q.status()
q.db.close()
states=[json.loads(line)["transfer"] for line in log.getvalue().splitlines()]
assert len(states)==ticks and states[-1]=="verified" and all(s=="partial" for s in states[:-1]),states
assert status["pending"]==0 and status["verified"]==1 and status["quarantined"]==0
assert run_stats["acknowledged_bytes"]==run_stats["attempted_bytes"]==payload_bytes
assert status["usage"][0]["payload_attempted"]==payload_bytes
restore=trial/"restored"
t=time.perf_counter()
receipt=receiver.Receiver(trial/"nas").restore(expected["device"],expected["event"],restore)
assert receipt==hashlib.sha256(body).hexdigest()
for f in expected["files"]:
    path=restore/f["name"]
    assert path.stat().st_size==f["bytes"]
    with path.open("rb") as src:
        assert hashlib.file_digest(src,"sha256").hexdigest()==f["sha256"]
restore_seconds=time.perf_counter()-t
print(json.dumps(run_stats|{"phase":phase,"payload_bytes":payload_bytes,"unique_MB_s":payload_bytes/elapsed/1e6,
                            "elapsed_seconds":elapsed,"stage_seconds":stage_seconds,"stage_sqlite_s":stage_sql_s,
                            "stage_sqlite_commits":stage_commits,"restore_seconds":restore_seconds,
                            "verified_files":len(expected["files"]),"receipt":receipt,"ticks":ticks,
                            "reserved_bytes":status["usage"][0]["reserved_bytes"],
                            "recorded_framed_bytes":status["usage"][0]["framed_request_bytes"],
                            "background_target_MB_s":bg_rate,"background":bg},separators=(",",":")))
