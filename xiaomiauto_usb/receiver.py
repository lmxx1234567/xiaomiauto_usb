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
import stat
import sys
from pathlib import Path

from .manifest import (MANIFEST, MAX_CHUNK, LARGE_CHUNK, WIDE_BINARY_CHUNK, MAX_MANIFEST, checked_path,
                       digest, hash_file, ident, inspect, load, parse, regular,
                       sync_dir, sync_tree, verify, write_file)

MAX_FRAME = 2 * MAX_MANIFEST + 2 * MAX_CHUNK
LARGE_FRAME = 2 * MAX_MANIFEST + 2 * LARGE_CHUNK

class Receiver:
    def __init__(self, root, *, large_chunks=False, wide_binary=False):
        if type(wide_binary) is not bool or (wide_binary and large_chunks is not True):
            raise ValueError("wide binary requires explicit large-chunk opt-in")
        self.max_chunk = WIDE_BINARY_CHUNK if wide_binary else LARGE_CHUNK if large_chunks is True else MAX_CHUNK
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name in ("archive", "staging"):
            (self.root / name).mkdir(exist_ok=True, mode=0o700)
        sync_dir(self.root)
        # Names established by this receiver process under its exclusive lock.
        # A fresh process re-establishes durability before using existing names.
        self._directories = {}
        self._markers = {}

    def _directory(self, path):
        if path == self.root:
            return
        self._directory(path.parent)
        path.mkdir(exist_ok=True, mode=0o700)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("unsafe directory")
        key = (info.st_dev, info.st_ino)
        if self._directories.get(path) != key:
            sync_dir(path.parent)
            self._directories[path] = key

    @staticmethod
    def _sync_file(path):
        if not regular(path):
            raise ValueError("not a regular file")
        with path.open("rb") as src:
            os.fsync(src.fileno())

    def _sync_verified(self, directory, obj):
        # Hash verification does not itself establish persistence of bytes
        # left visible after an earlier failed append or fsync.
        for f in obj["files"]:
            self._sync_file(checked_path(directory, f["name"]))
        self._sync_file(directory / MANIFEST)
        sync_tree(directory)

    def request(self, req, *, raw_data=None):
        if raw_data is not None and (not isinstance(raw_data,bytes) or req["op"]!="put" or "data" in req):
            raise ValueError("invalid raw payload")
        body = base64.b64decode(req["manifest"], validate=True)
        obj = parse(body)
        device, event = obj["device"], obj["event"]
        receipt = digest(body)
        with (self.root / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Bounded hints only; eviction forces a redundant safe sync.
            if len(self._directories) > 256 or len(self._markers) > 128:
                self._directories.clear()
                self._markers.clear()
            return self._request(req, body, obj, receipt, device, event, raw_data=raw_data)

    def _request(self, req, body, obj, receipt, device, event, *, raw_data=None):
        final = self.root / "archive" / device / event
        dest = self.root / "staging" / device / event
        if final.exists():
            if load(final)[0] != body:
                return {"state":"conflict"}
            # Re-verify on reconciliation, e.g. after NAS rollback or corruption.
            verify(final, body)
            self._sync_verified(final, obj)
            # An interrupted rename can be visible before either parent sync.
            self._directory(final.parent)
            self._directory(dest.parent)
            sync_dir(final.parent)
            sync_dir(dest.parent)
            return {"state":"receipt", "receipt":receipt}
        self._directory(final.parent)
        self._directory(dest)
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
        # If a previous marker rename/sync failed, the marker may be visible
        # but not durable. Establish persistence once per process/identity.
        info = marker.lstat()
        key = (info.st_dev, info.st_ino, receipt)
        if self._markers.get(marker) != key:
            self._sync_file(marker)
            sync_dir(dest)
            sync_dir(dest.parent)
            self._markers[marker] = key
        files = {f["name"]: f for f in obj["files"]}
        op = req["op"]
        if op == "status":
            offsets = {}
            for name, f in files.items():
                path = checked_path(dest, name)
                if path.exists():
                    if not regular(path) or path.stat().st_size > f["bytes"]:
                        raise ValueError("invalid staged part")
                    # A failed write/fsync may have left visible new bytes.
                    # Never report the offset until the bytes are synced again.
                    self._sync_file(path)
                    offsets[name] = path.stat().st_size
                else:
                    offsets[name] = 0
            sync_tree(dest)
            result = {"state":"pending", "offsets":offsets}
            if self.max_chunk >= LARGE_CHUNK:
                # Optional field understood by opt-in new senders; legacy
                # clients ignore it and still send at most MAX_CHUNK bytes.
                result["max_chunk_bytes"] = self.max_chunk
            return result
        if op == "put":
            name = req["name"]
            f = files[name]
            data = base64.b64decode(req["data"], validate=True) if raw_data is None else raw_data
            limit = min(self.max_chunk,LARGE_CHUNK) if raw_data is None else self.max_chunk
            offset = req["offset"]
            if type(offset) is not int or not 0 <= offset or not 0 < len(data) <= limit or offset + len(data) > f["bytes"]:
                raise ValueError("invalid chunk")
            path = checked_path(dest, name)
            self._directory(path.parent)
            if path.exists() and not regular(path):
                raise ValueError("invalid staged part")
            current = path.stat().st_size if path.exists() else 0
            if current > f["bytes"]:
                raise ValueError("invalid staged part")
            if current != offset:
                if path.exists():
                    self._sync_file(path)
                    sync_dir(path.parent)
                return {"state":"offset", "offset":current}
            with path.open("ab") as out:
                if out.write(data) != len(data):
                    raise OSError("short staged write")
                out.flush()
                os.fsync(out.fileno())
            # Ancestor entries were synced by _directory; this fsync makes
            # a newly created or previously unsynced file name durable.
            sync_dir(path.parent)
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
            self._sync_verified(dest, obj)
            if final.exists():
                raise ValueError("publication race")
            dest.rename(final)
            sync_dir(dest.parent)
            sync_dir(final.parent)
            # No growing per-event cache after publication; a later request
            # revalidates the immutable archive via the reconciliation branch.
            for path in tuple(self._directories):
                if path == dest or path.is_relative_to(dest):
                    self._directories.pop(path)
            self._markers.pop(marker, None)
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

def serve(root, inp=None, out=None, *, large_chunks=False):
    inp = inp or sys.stdin.buffer
    out = out or sys.stdout.buffer
    receiver = Receiver(root, large_chunks=large_chunks)
    frame_limit = LARGE_FRAME if large_chunks is True else MAX_FRAME
    while True:
        line = inp.readline(frame_limit + 1)
        if not line:
            return
        if len(line) > frame_limit or not line.endswith(b"\n"):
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
