"""Validation for v1 manifests and immutable synthetic event directories."""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

MAX_MANIFEST = 1024 * 1024
MAX_CHUNK = 256 * 1024  # legacy v1 frame and invariant tick-budget unit
LARGE_CHUNK = 1024 * 1024  # explicit bench opt-in, negotiated per status
WIDE_BINARY_CHUNK = 4 * LARGE_CHUNK  # isolated binary-only experiment
MANIFEST = "manifest.json"

def digest(body):
    return hashlib.sha256(body).hexdigest()

def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("invalid identifier")
    return value

def filename(value):
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError("invalid file name")
    parts = value.split("/")
    if any(not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,127}", p)
           or p.casefold() == MANIFEST for p in parts):
        raise ValueError("unsafe relative file name")
    return value

def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj

def parse(body):
    if len(body) > MAX_MANIFEST:
        raise ValueError("manifest too large")
    obj = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
    if not isinstance(obj, dict) or set(obj) != {"version", "device", "event", "files"} or type(obj["version"]) is not int or obj["version"] != 1:
        raise ValueError("unknown manifest schema")
    ident(obj["device"])
    ident(obj["event"])
    files = obj["files"]
    if not isinstance(files, list) or not files:
        raise ValueError("empty event")
    names = []
    for f in files:
        if not isinstance(f, dict) or set(f) != {"name", "bytes", "sha256"}:
            raise ValueError("invalid file entry")
        names.append(filename(f["name"]))
        if type(f["bytes"]) is not int or not 0 < f["bytes"] <= 2**63-1:
            raise ValueError("invalid size")
        if not isinstance(f["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", f["sha256"]):
            raise ValueError("invalid hash")
    folded = sorted(n.casefold().split("/") for n in names)
    if names != sorted(names) or len(set(names)) != len(names) or any(
        b[:len(a)] == a for a,b in zip(folded,folded[1:])
    ):
        raise ValueError("duplicate, overlapping or unsorted names")
    return obj

def regular(path):
    return stat.S_ISREG(path.lstat().st_mode)

def checked_path(root, name):
    """Roots are operator-owned; never follow symlinks inside an event."""
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("unsafe root")
    cur = root
    for p in name.split("/"):
        cur = cur / p
        if cur.is_symlink():
            raise ValueError("symlink")
    return cur

def hash_file(path):
    if not regular(path):
        raise ValueError("not a regular file")
    h = hashlib.sha256()
    with path.open("rb") as src:
        for data in iter(lambda: src.read(1024*1024), b""):
            h.update(data)
    return h.hexdigest()

def load(root):
    p = checked_path(root, MANIFEST)
    if not regular(p) or p.stat().st_size > MAX_MANIFEST:
        raise ValueError("invalid manifest file")
    body = p.read_bytes()
    return body, parse(body)

def inspect(root, body=None):
    """Validate paths, exact inventory and lengths without rehashing payload."""
    actual, obj = load(root)
    if body is not None and body != actual:
        raise ValueError("manifest changed")
    expected = {f["name"] for f in obj["files"]} | {MANIFEST}
    paths = set()
    for p in root.rglob("*"):
        if p.is_symlink() or not (p.is_dir() or regular(p)):
            raise ValueError("unsafe entry")
        if p.is_file():
            paths.add(p.relative_to(root).as_posix())
    if paths != expected:
        raise ValueError("missing or undeclared files")
    for f in obj["files"]:
        path = checked_path(root, f["name"])
        if path.stat().st_size != f["bytes"]:
            raise ValueError("file length mismatch")
    return actual,obj

def verify(root, body=None):
    actual,obj = inspect(root,body)
    for f in obj["files"]:
        if hash_file(checked_path(root,f["name"])) != f["sha256"]:
            raise ValueError("file verification failed")
    return actual

def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def write_file(path, data):
    with path.open("xb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    sync_dir(path.parent)

def sync_tree(root):
    for current, _, _ in os.walk(root, topdown=False):
        sync_dir(Path(current))
