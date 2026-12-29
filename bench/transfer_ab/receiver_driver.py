"""Isolated benchmark forced command: record real receiver fsync/hash timing."""
import inspect
import json
import os
from pathlib import Path
import stat
import sys
import time

source,nas,metrics,large=sys.argv[1:]
sys.path.insert(0,source)
from mvp import manifest, receiver
stats={"file_sync_count":0,"file_sync_s":0.,"dir_sync_count":0,"dir_sync_s":0.,
       "other_sync_count":0,"other_sync_s":0.,"hash_bytes":0,"hash_s":0.,"hash_calls":0}
real_sync=os.fsync
real_hash=manifest.hash_file
def synced(fd):
    mode=os.fstat(fd).st_mode
    kind="dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else "other"
    start=time.perf_counter()
    try:
        return real_sync(fd)
    finally:
        stats[kind+"_sync_s"]+=time.perf_counter()-start
        stats[kind+"_sync_count"]+=1

def hashed(path):
    size=path.stat().st_size
    start=time.perf_counter()
    try:
        return real_hash(path)
    finally:
        stats["hash_s"]+=time.perf_counter()-start
        stats["hash_bytes"]+=size
        stats["hash_calls"]+=1

os.fsync=synced
manifest.hash_file=receiver.hash_file=hashed
try:
    if large=="1":
        assert "large_chunks" in inspect.signature(receiver.serve).parameters
        receiver.serve(nas,large_chunks=True)
    else:
        receiver.serve(nas)
finally:
    os.fsync=real_sync
    with open(metrics,"a",encoding="utf-8") as out:
        out.write(json.dumps(stats,separators=(",",":"))+"\n")
