"""Experimental MiCam candidate adapter. Not a qualified Xiaomi YU7 format.

All grouping, camera names, sidecars and media thresholds are explicit profile
choices inferred from public SU7 clues. Unknown layouts fail closed. Only an
already-isolated source view may be scanned; source files are never changed.
"""
import json
import math
import os
import stat
import sys
import re
import subprocess
import shutil
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from .manifest import digest, filename, hash_file, ident, parse, regular
from .timing import phase
from .snapshot_mount import PinnedView


@dataclass(frozen=True)
class Profile:
    device: str
    sentry_path: str
    filename_pattern: str
    views: tuple
    sidecars: tuple
    min_duration_seconds: float

    @classmethod
    def load(cls, path):
        obj = json.loads(Path(path).read_text())
        if set(obj) != {"device","sentry_path","filename_pattern","views","sidecars","min_duration_seconds"}:
            raise ValueError("invalid profile fields")
        ident(obj["device"])
        filename(obj["sentry_path"])
        pat = re.compile(obj["filename_pattern"])
        if not {"segment","camera"} <= pat.groupindex.keys():
            raise ValueError("pattern must name segment and camera")
        views = obj["views"]
        sidecars = obj["sidecars"]
        if (not isinstance(views,list) or not views or len(set(views))!=len(views)
                or not isinstance(sidecars,list) or len(set(sidecars))!=len(sidecars)):
            raise ValueError("invalid views or sidecars")
        for view in views:
            ident(view)
        for sidecar in sidecars:
            filename(sidecar)
            if "/" in sidecar or sidecar.lower().endswith(".mp4"):
                raise ValueError("sidecars must be simple non-video filenames")
        minimum = obj["min_duration_seconds"]
        if type(minimum) not in (int,float) or not math.isfinite(minimum) or minimum <= 0:
            raise ValueError("invalid minimum duration")
        return cls(obj["device"], obj["sentry_path"], obj["filename_pattern"],
                   tuple(views),tuple(sidecars),float(minimum))


def probe_duration(path):
    """Check for a readable MP4 video track. Full decode/vehicle closure remains unproven."""
    command=["ffprobe","-v","error","-show_entries",
             "format=format_name,duration:stream=codec_type","-of","json"]
    if sys.platform=="linux":
        # Do not resolve a pathname through a potentially replaced mount for
        # an external process. Inherit the exact opened regular-file fd.
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("invalid media file")
            r=subprocess.run(command+[f"/proc/self/fd/{fd}"],pass_fds=(fd,),
                             capture_output=True,timeout=30,check=True)
        finally:
            os.close(fd)
    else:
        r=subprocess.run(command+[str(path.resolve())],
                         capture_output=True,timeout=30,check=True)
    info = json.loads(r.stdout)
    if "mp4" not in info["format"]["format_name"].split(",") or not any(
        s.get("codec_type") == "video" for s in info.get("streams",[])
    ):
        raise ValueError("not a readable MP4 video")
    seconds=float(info["format"]["duration"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("invalid duration")
    return seconds


def safe_directory(root, relative):
    pinned=isinstance(root,PinnedView)
    if pinned:
        root.check()
    root = Path(root)
    if (not pinned and root.is_symlink()) or not root.is_dir():
        raise ValueError("invalid snapshot root")
    for part in relative.split("/"):
        root = root / part
        if root.is_symlink() or not root.is_dir():
            raise ValueError("candidate directory missing or unsafe")
    return root


def discover(root, profile):
    """Nested event directories only. Flat timestamp clips are deliberately held.

    A flat directory has no proven event-boundary rule; treating each timestamp
    as a complete event could publish partial events.
    """
    return sorted(safe_directory(root,profile.sentry_path).iterdir())


def event_key(folder, profile):
    """Stable source identity; useful as an ordering hint, never a content proof."""
    return "micam-"+digest((profile.sentry_path+"/"+filename(folder.name)).encode())[:32]


class MediaProbeCache:
    """Bounded scanner-local successful probe results, never an observation.

    A path/size match only chooses hash-first ordering. Full current-content
    SHA-256 must match before reusing the duration. The caller must guarantee
    independent immutable views; this cache must not cross scanner processes.
    """
    def __init__(self, capacity=1024):
        if capacity < 1:
            raise ValueError("invalid cache capacity")
        self.capacity=capacity
        self.entries=OrderedDict()

    def get(self, key):
        return self.entries.get(key)

    def clear(self):
        self.entries.clear()

    def put(self, key, result):
        self.entries[key]=result
        self.entries.move_to_end(key)
        while len(self.entries)>self.capacity:
            self.entries.popitem(last=False)


def event_manifest(folder, profile, probe=probe_duration, *, timing=None, _probe_cache=None):
    """Build a stable v1 manifest from one candidate nested event."""
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("unknown/flat event layout")
    filename(folder.name)
    groups={}
    files=[]
    media=[]
    with phase(timing, "candidate_inventory"):
        for path in sorted(folder.iterdir()):
            name=filename(path.name)
            if path.is_symlink() or not regular(path) or path.stat().st_size <= 0:
                raise ValueError("unsafe or empty file")
            match=re.fullmatch(profile.filename_pattern,name)
            if match:
                camera,segment=match["camera"],match["segment"]
                if camera not in profile.views or not segment or camera in groups.setdefault(segment,set()):
                    raise ValueError("unknown or duplicate camera")
                groups[segment].add(camera)
                media.append(path)
            elif name not in profile.sidecars:
                raise ValueError("unknown file type")
            files.append((name,path))
        if not groups or any(cameras != set(profile.views) for cameras in groups.values()):
            raise ValueError("missing expected camera")
    event=event_key(folder,profile)
    # Do not inherit validation across a probe executable replacement or
    # removal during a running process. A callable fixture is scoped by identity.
    probe_identity=probe
    if _probe_cache is not None and probe is probe_duration:
        executable=shutil.which("ffprobe")
        try:
            info=os.stat(executable) if executable else None
        except OSError:
            info=None
        if info is None:
            _probe_cache=None
        else:
            probe_identity=(probe,executable,info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    hashed={}
    accepted=[]
    def hash_content(path):
        size=path.stat().st_size
        with phase(timing, "candidate_hash"):
            sha=hash_file(path)
        if timing is not None:
            timing.count("source_hash_bytes",size)
        hashed[path]=(size,sha)
        return size,sha

    for path in media:
        # Only prior successful immutable results can take the hash-first
        # branch. A same-length but changed clip always goes through ffprobe.
        key=(profile,event,path.name,probe_identity)
        old=_probe_cache.get(key) if _probe_cache is not None else None
        if old is not None and old[0]==path.stat().st_size:
            size,sha=hash_content(path)
        else:
            size=sha=None
        if old is not None and (size,sha)==old[:2]:
            duration=old[2]
            if timing is not None:
                timing.count("media_probe_reused",1)
        else:
            try:
                with phase(timing, "media_probe"):
                    duration=probe(path)
            except (subprocess.SubprocessError,KeyError,ValueError,OSError,TypeError) as exc:
                raise ValueError("invalid media") from exc
        if not math.isfinite(duration) or duration < profile.min_duration_seconds:
            raise ValueError("clip shorter than configured minimum")
        accepted.append((key,path,duration))
    # New media retains the early negative filter. Every accepted file,
    # including every cached video and sidecar, is fully hashed in this view.
    records=[]
    for name,path in files:
        size,sha=hashed[path] if path in hashed else hash_content(path)
        records.append({"name":name,"bytes":size,"sha256":sha})
    # Hash the source identity, not content; reused folder with changed bytes
    # must conflict, never silently become another event.
    obj={"version":1,"device":profile.device,"event":event,"files":records}
    body=json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
    parsed=parse(body)
    if _probe_cache is not None:
        for key,path,duration in accepted:
            _probe_cache.put(key,(*hashed[path],duration))
    return body,parsed
