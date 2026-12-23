"""Reviewable Linux bench commands for disposable images and isolated snapshots.

No command from this generator is executed. It deliberately does not mount a
live backing image, create/delete a block-device partition or repair a filesystem.
"""
import argparse
import os
from pathlib import Path
import re
import shlex


def image_path(value):
    p=Path(value)
    if p.is_symlink() or not p.is_file() or p.name!="disposable.img" or p.stat().st_nlink!=1:
        raise ValueError("expected disposable regular image")
    return p.resolve(strict=True)


def snapshot_commands(image,inbox,sequence,reserve_mib=1024):
    image=image_path(image)
    inbox=Path(inbox)
    if inbox.is_symlink() or not inbox.is_dir() or not re.fullmatch(r"[0-9]{20}",sequence) or reserve_mib<64:
        raise ValueError("invalid inbox, sequence or reserve")
    inbox=inbox.resolve(strict=True)
    source=image.parent
    if source==Path("/") or source.is_relative_to(inbox) or inbox.is_relative_to(source):
        raise ValueError("source subvolume and inbox must be distinct")
    # The source must contain ONLY the disposable backing image.
    if set(source.iterdir())!={image}:
        raise ValueError("dedicated disposable source subvolume required")
    target=inbox/sequence
    tmp=inbox/(".publishing-"+sequence)
    if target.exists() or any(re.fullmatch(r"\.publishing-[0-9]{20}",p.name) for p in inbox.iterdir()):
        raise ValueError("sequence exists or unfinished publication; reconcile before next")
    if any(p.name.isdecimal() and len(p.name)==20 and p.name>=sequence for p in inbox.iterdir()):
        raise ValueError("sequence must increase")
    q=shlex.quote
    snap=tmp/"snapshot"
    view=tmp/"view"
    # No repair flag. If any check fails there is no READY final sequence.
    return [
        "test ! -e "+q(str(target)),
        "test ! -e "+q(str(tmp)),
        "btrfs subvolume show "+q(str(source))+" >/dev/null",
        "test \"$(ls -A -- "+q(str(source))+")\" = disposable.img",
        "source_uuid=$(findmnt -n -T "+q(str(source))+" -o UUID)",
        "inbox_uuid=$(findmnt -n -T "+q(str(inbox))+" -o UUID)",
        'test -n "$source_uuid"',
        'test "$source_uuid" = "$inbox_uuid"',
        "for p in "+q(str(inbox))+"/.publishing-*; do [ ! -e \"$p\" ] && [ ! -L \"$p\" ] || exit 1; done",
        "xiaomiauto-usb storage-headroom "+q(str(image))+" "+q(str(inbox))+" --reserve-mib "+str(reserve_mib),
        "mkdir -- "+q(str(tmp)),
        "btrfs subvolume snapshot -r "+q(str(source))+" "+q(str(snap)),
        "test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "fsck.exfat -n "+q(str(snap/image.name)),
        "mkdir -- "+q(str(view)),
        "mount -t exfat -o loop,ro,nosuid,nodev,noexec "+q(str(snap/image.name))+" "+q(str(view)),
        "mountpoint -q "+q(str(view)),
        "findmnt -n -M "+q(str(view))+" -o OPTIONS | tr , '\\n' | grep -Fx ro >/dev/null",
        "xiaomiauto-usb snapshot-check "+q(str(tmp)),
        "touch -- "+q(str(tmp/"READY")),
        "sync -f "+q(str(tmp)),
        "mv -T -- "+q(str(tmp))+" "+q(str(target)),
        "sync -f "+q(str(inbox)),
    ]


def paths(inbox,sequence):
    inbox=Path(inbox)
    if inbox.is_symlink() or not inbox.is_dir() or not re.fullmatch(r"[0-9]{20}",sequence):
        raise ValueError("invalid inbox or sequence")
    return inbox.resolve(strict=True),inbox.resolve(strict=True)/sequence


def checked_contents(target,allowed):
    if target.is_symlink() or not target.is_dir():
        raise ValueError("unsafe snapshot directory")
    entries=list(target.iterdir())
    if any(p.is_symlink() or p.name not in allowed for p in entries):
        raise ValueError("unsafe snapshot entries")
    return {p.name for p in entries}


def ro_mount_plan(target,image):
    q=shlex.quote
    snap,view=target/"snapshot",target/"view"
    return [
        "test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "if mountpoint -q "+q(str(view))+"; then",
        "  xiaomiauto-usb snapshot-check "+q(str(target)),
        "else",
        "  test -z \"$(ls -A -- "+q(str(view))+")\"",
        "  fsck.exfat -n "+q(str(image)),
        "  mount -t exfat -o loop,ro,nosuid,nodev,noexec "+q(str(image))+" "+q(str(view)),
        "  xiaomiauto-usb snapshot-check "+q(str(target)),
        "fi",
    ]


def release_commands(inbox,sequence,consumed):
    if not re.fullmatch(r"[0-9]{20}",consumed) or sequence>consumed:
        raise ValueError("snapshot not consumed")
    inbox,target=paths(inbox,sequence)
    q=shlex.quote
    if not target.exists() and not target.is_symlink():
        return ["test ! -e "+q(str(target))]
    names=checked_contents(target,{"snapshot","view","READY","RELEASING"})
    if not names:
        return ["rmdir -- "+q(str(target))]
    snap,view,ready,marker=(target/n for n in ("snapshot","view","READY","RELEASING"))
    if (snap.exists() and not snap.is_dir() or view.exists() and not view.is_dir() or
        ready.exists() and not ready.is_file() or marker.exists() and not marker.is_file()):
        raise ValueError("invalid release entries")
    if not marker.exists() and names!={"snapshot","view","READY"}:
        raise ValueError("not a published snapshot or interrupted release")
    if snap.exists():
        image_path(snap/"disposable.img")
    # Persist release intent before unmount or delete, after the caller has
    # acknowledged consumption. Only known files in this exact directory can
    # be removed. Retry after any prefix of commands, including empty target.
    prefix=[] if marker.exists() else [
        "test -f "+q(str(ready)),
        "test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "if mountpoint -q "+q(str(view))+"; then xiaomiauto-usb snapshot-check "+q(str(target))+"; fi",
        "touch -- "+q(str(marker)),
        "sync -f "+q(str(target)),
    ]
    return prefix+[
        "test -f "+q(str(marker)),
        "if mountpoint -q "+q(str(view))+"; then",
        "  xiaomiauto-usb snapshot-check "+q(str(target)),
        "  umount "+q(str(view)),
        "fi",
        "if test -d "+q(str(view))+"; then test -z \"$(ls -A -- "+q(str(view))+")\"; fi",
        "if test -d "+q(str(snap))+"; then",
        "  test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "  btrfs subvolume delete "+q(str(snap)),
        "fi",
        "sync -f "+q(str(inbox)),
        "if test -d "+q(str(view))+"; then rmdir -- "+q(str(view))+"; fi",
        "rm -f -- "+q(str(ready)),
        "rm -- "+q(str(marker)),
        "rmdir -- "+q(str(target)),
        "sync -f "+q(str(inbox)),
    ]


def remount_commands(inbox,sequence):
    _,target=paths(inbox,sequence)
    names=checked_contents(target,{"snapshot","view","READY"})
    if names!={"snapshot","view","READY"} or not (target/"READY").is_file() or not (target/"view").is_dir():
        raise ValueError("not a published disposable snapshot")
    return ro_mount_plan(target,image_path(target/"snapshot/disposable.img"))


def resume_publish_commands(inbox,sequence):
    inbox,target=paths(inbox,sequence)
    tmp=inbox/(".publishing-"+sequence)
    if target.exists() or target.is_symlink() or any(
        (p.name.isdecimal() and len(p.name)==20 and p.name>=sequence) or
        (re.fullmatch(r"\.publishing-[0-9]{20}",p.name) and
         p.name.removeprefix(".publishing-")<sequence) for p in inbox.iterdir()):
        raise ValueError("sequence cannot be published out of order")
    names=checked_contents(tmp,{"snapshot","view","READY"})
    if "snapshot" not in names:
        raise ValueError("no isolated snapshot yet; inspect empty staging separately")
    if (tmp/"READY").exists() and not (tmp/"READY").is_file():
        raise ValueError("invalid READY")
    image=image_path(tmp/"snapshot/disposable.img")
    view=tmp/"view"
    q=shlex.quote
    prefix=["test ! -e "+q(str(target))]
    if not view.exists():
        prefix.append("mkdir -- "+q(str(view)))
    elif not view.is_dir():
        raise ValueError("invalid view")
    return prefix+ro_mount_plan(tmp,image)+[
        "touch -- "+q(str(tmp/"READY")),
        "sync -f "+q(str(tmp)),
        "mv -T -- "+q(str(tmp))+" "+q(str(target)),
        "sync -f "+q(str(inbox)),
    ]


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    s=sub.add_parser("snapshot")
    s.add_argument("image")
    s.add_argument("inbox")
    s.add_argument("sequence")
    s.add_argument("--reserve-mib",type=int,default=1024)
    s=sub.add_parser("release")
    s.add_argument("inbox")
    s.add_argument("sequence")
    s.add_argument("--consumed-sequence",required=True)
    s.add_argument("--confirm-disposable",action="store_true",required=True)
    m=sub.add_parser("remount")
    m.add_argument("inbox")
    m.add_argument("sequence")
    m=sub.add_parser("resume-publish")
    m.add_argument("inbox")
    m.add_argument("sequence")
    a=p.parse_args()
    if a.action=="snapshot":
        lines=snapshot_commands(a.image,a.inbox,a.sequence,a.reserve_mib)
    elif a.action=="release":
        lines=release_commands(a.inbox,a.sequence,a.consumed_sequence)
    elif a.action=="remount":
        lines=remount_commands(a.inbox,a.sequence)
    else:
        lines=resume_publish_commands(a.inbox,a.sequence)
    print("#!/bin/sh\nset -eu\n# Disposable bench only. Review before running as root.\n"+"\n".join(lines))

if __name__=="__main__":
    main()
