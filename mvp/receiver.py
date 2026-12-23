"""Durable receiver with resumable writes and verified atomic publication.

The receiver root is private to its service account. Remote clients only use
the framed protocol and cannot access the filesystem directly.
"""
import base64
import errno
import fcntl
import json
import os
import shutil
import sys
from pathlib import Path

from .manifest import (MANIFEST, MAX_CHUNK, MAX_MANIFEST, checked_path,
                       digest, hash_file, ident, inspect, load, parse, regular,
                       sync_dir, sync_tree, verify, write_file)

MAX_FRAME = 2 * MAX_MANIFEST + 2 * MAX_CHUNK

class Receiver:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in ("archive", "staging"):
            (self.root / name).mkdir(exist_ok=True, mode=0o700)
        sync_dir(self.root)

    def request(self, req):
        body = base64.b64decode(req["manifest"], validate=True)
        obj = parse(body)
        device, event = obj["device"], obj["event"]
        receipt = digest(body)
        with (self.root / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._request(req, body, obj, receipt, device, event)

    def _request(self, req, body, obj, receipt, device, event):
        final = self.root / "archive" / device / event
        dest = self.root / "staging" / device / event
        if final.exists():
            if load(final)[0] != body:
                return {"state":"conflict"}
            # Re-verify on reconciliation, e.g. after NAS rollback or corruption.
            verify(final, body)
            sync_dir(final.parent)
            return {"state":"receipt", "receipt":receipt}
        for folder in (dest.parent, final.parent):
            folder.mkdir(exist_ok=True, mode=0o700)
            sync_dir(folder.parent)
        dest.mkdir(exist_ok=True, mode=0o700)
        sync_dir(dest.parent)
        marker = dest / MANIFEST
        if marker.exists():
            if load(dest)[0] != body:
                return {"state":"conflict"}
        else:
            # A crash before this boundary leaves only an empty directory.
            if any(dest.iterdir()):
                raise ValueError("unidentified staging directory")
            tmp = dest.parent / (".manifest-" + event)
            if tmp.exists():
                tmp.unlink()
            write_file(tmp, body)
            os.replace(tmp, marker)
            sync_dir(dest)
            sync_dir(tmp.parent)
        files = {f["name"]: f for f in obj["files"]}
        op = req["op"]
        if op == "status":
            offsets = {}
            for name, f in files.items():
                path = checked_path(dest, name)
                if path.exists():
                    if not regular(path) or path.stat().st_size > f["bytes"]:
                        raise ValueError("invalid staged part")
                    offsets[name] = path.stat().st_size
                else:
                    offsets[name] = 0
            return {"state":"pending", "offsets":offsets}
        if op == "put":
            name = req["name"]
            f = files[name]
            data = base64.b64decode(req["data"], validate=True)
            offset = req["offset"]
            if type(offset) is not int or not 0 <= offset or not 0 < len(data) <= MAX_CHUNK or offset + len(data) > f["bytes"]:
                raise ValueError("invalid chunk")
            path = checked_path(dest, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and not regular(path):
                raise ValueError("invalid staged part")
            current = path.stat().st_size if path.exists() else 0
            if current != offset:
                return {"state":"offset", "offset":current}
            with path.open("ab") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            sync_tree(dest)
            return {"state":"offset", "offset":offset + len(data)}
        if op == "commit":
            for name, f in files.items():
                path = checked_path(dest, name)
                if not path.exists() or path.stat().st_size != f["bytes"]:
                    return {"state":"partial"}
            inspect(dest,body)
            for name,f in files.items():
                path=checked_path(dest,name)
                if hash_file(path) != f["sha256"]:
                    path.unlink()
                    sync_dir(path.parent)
                    return {"state":"corrupt"}
            sync_tree(dest)
            if final.exists():
                raise ValueError("publication race")
            dest.rename(final)
            sync_dir(dest.parent)
            sync_dir(final.parent)
            return {"state":"receipt","receipt":receipt}
        raise ValueError("unknown operation")

    def restore(self, device, event, target):
        source = self.root / "archive" / ident(device) / ident(event)
        body = verify(source)
        target = Path(target)
        if target.exists():
            raise ValueError("restore destination must not exist")
        shutil.copytree(source, target)
        verify(target, body)
        return digest(body)

def serve(root, inp=None, out=None):
    inp = inp or sys.stdin.buffer
    out = out or sys.stdout.buffer
    receiver = Receiver(root)
    while True:
        line = inp.readline(MAX_FRAME + 1)
        if not line:
            return
        if len(line) > MAX_FRAME or not line.endswith(b"\n"):
            return
        try:
            req = json.loads(line)
            res = receiver.request(req)
        except OSError as exc:
            res = {"state":"full" if exc.errno in (errno.ENOSPC, errno.EDQUOT) else "error"}
        except (ValueError, KeyError, TypeError):
            # Never expose private paths, content, credentials or exception text.
            res = {"state":"error"}
        out.write(json.dumps(res, separators=(",",":")).encode() + b"\n")
        out.flush()
