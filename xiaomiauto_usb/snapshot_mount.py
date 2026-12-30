"""Fail-closed identity checks for a disposable isolated exFAT loop view."""
import argparse
import contextlib
import os
import re
from pathlib import Path
import stat


class SnapshotMountUnavailable(OSError):
    """The persisted snapshot exists but its isolated mount is not verified."""


def unescape(value):
    return re.sub(r"\\([0-7]{3})",lambda match: chr(int(match[1],8)),value)


def mount_identity(view,image,fd,*,mountinfo=Path("/proc/self/mountinfo"),
                   sysfs=Path("/sys/dev/block"),fdinfo=Path("/proc/self/fdinfo")):
    """Check exact read-only exFAT mount ID and loop backing file, no root needed."""
    try:
        view,image=Path(view),Path(image)
        if (view.is_symlink() or image.is_symlink() or image.parent.is_symlink() or
            not stat.S_ISREG(image.stat().st_mode) or image.stat().st_nlink!=1):
            raise SnapshotMountUnavailable()
        view=view.resolve(strict=True)
        image=image.resolve(strict=True)
        current=os.fstat(fd)
        device=f"{os.major(current.st_dev)}:{os.minor(current.st_dev)}"
        # Verify the open descriptor's mount, not merely the path's filesystem.
        ids=[line.split()[1] for line in (fdinfo/str(fd)).read_text().splitlines()
             if line.startswith("mnt_id:")]
        if len(ids)!=1:
            raise SnapshotMountUnavailable()
        mount_id=ids[0]
        matches=[]
        for entry in mountinfo.read_text().splitlines():
            left,right=entry.split(" - ",1)
            fields,fs=left.split(),right.split()
            # A nested mount can redirect a descriptor-relative pathname,
            # even when the bind source has the same filesystem device.
            # Any descendant has a direct child of this mount in mountinfo.
            if fields[1]==mount_id:
                raise SnapshotMountUnavailable()
            if fields[0]==mount_id:
                matches.append((fields,fs))
        if len(matches)!=1:
            raise SnapshotMountUnavailable()
        fields,fs=matches[0]
        if (fields[2]!=device or unescape(fields[3])!="/" or
            unescape(fields[4])!=str(view) or "ro" not in fields[5].split(",") or
            fs[0]!="exfat" or "ro" not in fs[2].split(",")):
            raise SnapshotMountUnavailable()
        block=sysfs/device
        backing=(block/"loop/backing_file").read_text().rstrip("\n")
        if not backing.startswith("/") or Path(backing).resolve(strict=True)!=image:
            raise SnapshotMountUnavailable()
        if (block/"ro").read_text().strip()!="1":
            raise SnapshotMountUnavailable()
        return mount_id,device
    except (OSError,ValueError,IndexError) as exc:
        # No path, source or metadata in diagnostics.
        raise SnapshotMountUnavailable("snapshot_mount_unavailable") from exc


class PinnedView:
    """A verified Linux mount descriptor, not a mutable pathname alias."""
    def __init__(self,view,image,fd,identity):
        self.view,self.image,self.fd,self.identity=view,image,fd,identity

    def __fspath__(self):
        if self.fd is None:
            raise SnapshotMountUnavailable("snapshot_mount_unavailable")
        return f"/proc/self/fd/{self.fd}"

    def check(self):
        """Reject detached/replaced views before authorizing progress."""
        if self.fd is None or mount_identity(self.view,self.image,self.fd)!=self.identity:
            raise SnapshotMountUnavailable("snapshot_mount_unavailable")
        try:
            new_fd=os.open(self.view,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        except OSError as exc:
            raise SnapshotMountUnavailable("snapshot_mount_unavailable") from exc
        try:
            if mount_identity(self.view,self.image,new_fd)!=self.identity:
                raise SnapshotMountUnavailable("snapshot_mount_unavailable")
        finally:
            os.close(new_fd)


@contextlib.contextmanager
def verified_view(item):
    """Access through the actual pinned mount; recheck before ACK."""
    item=Path(item)
    view=item/"view"
    image=item/"snapshot/disposable.img"
    if item.is_symlink() or view.is_symlink():
        raise SnapshotMountUnavailable("snapshot_mount_unavailable")
    try:
        fd=os.open(view,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    except OSError as exc:
        raise SnapshotMountUnavailable("snapshot_mount_unavailable") from exc
    pinned=None
    try:
        pinned=PinnedView(view,image,fd,mount_identity(view,image,fd))
        pinned.check()
        yield pinned
        pinned.check()
    finally:
        if pinned is not None:
            pinned.fd=None
        os.close(fd)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("snapshot",type=Path)
    a=p.parse_args()
    with verified_view(a.snapshot):
        print("verified isolated read-only mount")


if __name__=="__main__":
    main()
