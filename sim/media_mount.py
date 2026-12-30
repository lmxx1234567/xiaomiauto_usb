"""Linux mount-fence reference for disposable media tests, not a drive adapter.

The expected device/filesystem/root and commissioning marker come from an
independently verified local adapter. They do not attest physical hardware.
Read only: no mount, format, mutation or implicit commissioning.
"""
import contextlib
from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat

from sim.media_service import MountProof
from xiaomiauto_usb.snapshot_mount import unescape

MARKER = ".xiaomiauto-media"


class MediaMountUnavailable(OSError):
    pass


def _fail():
    return MediaMountUnavailable("media_mount_unavailable")


def _mount_id(fd):
    matches=[line.split()[1] for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
             if line.startswith("mnt_id:")]
    if len(matches)!=1:
        raise _fail()
    return matches[0]


def _device(info):
    return f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}"


def _parts(name):
    if (type(name) is not str or not name or name.startswith("/") or
            any(c in name for c in ("\x00","\n","\r"))):
        raise _fail()
    parts=name.split("/")
    if any(part in ("",".","..") or len(part.encode("utf-8"))>255 for part in parts):
        raise _fail()
    return parts


@dataclass(frozen=True)
class ExpectedMount:
    proof: MountProof
    device: str
    filesystem: str
    root: str = "/"

    def marker(self):
        if (not re.fullmatch(r"[0-9]+:[0-9]+",self.device)
                or not re.fullmatch(r"[a-zA-Z0-9_-]+",self.filesystem)
                or not isinstance(self.root,str) or not self.root.startswith("/")):
            raise ValueError("invalid synthetic mount expectation")
        return ("v1 "+" ".join(self.proof.fields())+"\n").encode("ascii")


class MountFence:
    """Hold a real directory descriptor; all reads resolve relative to it."""
    def __init__(self, path, expected):
        self.path=Path(path)
        self.expected=expected
        self.marker=expected.marker()
        self.fd=None

    def _open_root(self):
        if not self.path.is_absolute() or self.path.resolve(strict=True)!=self.path:
            raise _fail()
        return os.open(self.path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)

    def _identity(self,fd):
        info=os.fstat(fd)
        current=_mount_id(fd)
        matches=[]
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            left,right=line.split(" - ",1)
            fields,fs=left.split(),right.split()
            if fields[0]==current:
                matches.append((fields,fs))
        if len(matches)!=1:
            raise _fail()
        fields,fs=matches[0]
        if (not stat.S_ISDIR(info.st_mode) or fields[2]!=_device(info)
                or fields[2]!=self.expected.device
                or unescape(fields[3])!=self.expected.root
                or unescape(fields[4])!=str(self.path)
                or fs[0]!=self.expected.filesystem):
            raise _fail()
        return current,info.st_dev,info.st_ino

    @contextlib.contextmanager
    def _open_relative(self,name):
        parts=_parts(name)
        fd=os.dup(self.fd)
        try:
            for i,part in enumerate(parts):
                flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
                if i<len(parts)-1:
                    flags|=os.O_DIRECTORY
                next_fd=os.open(part,flags,dir_fd=fd)
                os.close(fd)
                fd=next_fd
                if _mount_id(fd)!=self.identity[0] or os.fstat(fd).st_dev!=self.identity[1]:
                    raise _fail()
            info=os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                raise _fail()
            yield fd
        finally:
            os.close(fd)

    def _check_marker(self):
        with self._open_relative(MARKER) as fd:
            # A fixed, exact record; no unbounded read or symlink.
            if os.fstat(fd).st_size!=len(self.marker):
                raise _fail()
            if os.read(fd,len(self.marker)+1)!=self.marker:
                raise _fail()

    def __enter__(self):
        try:
            self.fd=self._open_root()
            self.identity=self._identity(self.fd)
            self.check()
            return self
        except (OSError,ValueError,IndexError):
            self.close()
            raise _fail() from None

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd=None

    def __exit__(self,*args):
        self.close()

    def check(self):
        try:
            if self.fd is None or self._identity(self.fd)!=self.identity:
                raise _fail()
            current=self._open_root()
            try:
                if self._identity(current)!=self.identity:
                    raise _fail()
            finally:
                os.close(current)
            self._check_marker()
        except (OSError,ValueError,IndexError):
            raise _fail() from None

    @contextlib.contextmanager
    def open_file(self,name):
        """Read the pinned mount, and reject successful return after replacement."""
        self.check()
        try:
            with self._open_relative(name) as fd:
                yield fd
            self.check()
        except (OSError,ValueError,IndexError):
            raise _fail() from None
