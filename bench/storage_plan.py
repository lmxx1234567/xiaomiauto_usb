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


def snapshot_commands(image,inbox,sequence):
    image=image_path(image)
    inbox=Path(inbox)
    if inbox.is_symlink() or not inbox.is_dir() or not re.fullmatch(r"[0-9]{20}",sequence):
        raise ValueError("invalid inbox or sequence")
    inbox=inbox.resolve(strict=True)
    source=image.parent
    if source==Path("/") or source.is_relative_to(inbox) or inbox.is_relative_to(source):
        raise ValueError("source subvolume and inbox must be distinct")
    target=inbox/sequence
    tmp=inbox/(".publishing-"+sequence)
    if target.exists() or tmp.exists():
        raise ValueError("sequence already exists; reconcile separately")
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
        "source_uuid=$(findmnt -n -T "+q(str(source))+" -o UUID)",
        "inbox_uuid=$(findmnt -n -T "+q(str(inbox))+" -o UUID)",
        'test -n "$source_uuid"',
        'test "$source_uuid" = "$inbox_uuid"',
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


def release_commands(inbox,sequence,consumed):
    inbox=Path(inbox)
    if (inbox.is_symlink() or not inbox.is_dir() or
        not re.fullmatch(r"[0-9]{20}",sequence) or not re.fullmatch(r"[0-9]{20}",consumed)
        or sequence>consumed):
        raise ValueError("snapshot not consumed")
    target=inbox.resolve(strict=True)/sequence
    snap=target/"snapshot"
    view=target/"view"
    ready=target/"READY"
    if any(p.is_symlink() for p in (target,snap,view,ready)) or not ready.is_file() or not snap.is_dir() or not view.is_dir():
        raise ValueError("not a published disposable snapshot")
    q=shlex.quote
    return [
        "test -f "+q(str(ready)),
        "test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "xiaomiauto-usb snapshot-check "+q(str(target)),
        "umount "+q(str(view)),
        "btrfs subvolume delete "+q(str(snap)),
        "rm -- "+q(str(ready)),
        "rmdir -- "+q(str(view))+" "+q(str(target)),
        "sync -f "+q(str(inbox.resolve())),
    ]



def remount_commands(inbox,sequence):
    inbox=Path(inbox)
    if inbox.is_symlink() or not inbox.is_dir() or not re.fullmatch(r"[0-9]{20}",sequence):
        raise ValueError("invalid inbox or sequence")
    target=inbox.resolve(strict=True)/sequence
    snap=target/"snapshot"
    view=target/"view"
    ready=target/"READY"
    if any(p.is_symlink() for p in (target,snap,view,ready)) or not ready.is_file() or not view.is_dir():
        raise ValueError("not a published disposable snapshot")
    image=image_path(snap/"disposable.img")
    q=shlex.quote
    return [
        "test -f "+q(str(ready)),
        "test \"$(btrfs property get -ts "+q(str(snap))+" ro)\" = ro=true",
        "if mountpoint -q "+q(str(view))+"; then xiaomiauto-usb snapshot-check "+q(str(target))+"; exit; fi",
        "test -z \"$(ls -A -- "+q(str(view))+")\"",
        "fsck.exfat -n "+q(str(image)),
        "mount -t exfat -o loop,ro,nosuid,nodev,noexec "+q(str(image))+" "+q(str(view)),
        "xiaomiauto-usb snapshot-check "+q(str(target)),
    ]

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    s=sub.add_parser("snapshot")
    s.add_argument("image")
    s.add_argument("inbox")
    s.add_argument("sequence")
    s=sub.add_parser("release")
    s.add_argument("inbox")
    s.add_argument("sequence")
    s.add_argument("--consumed-sequence",required=True)
    s.add_argument("--confirm-disposable",action="store_true",required=True)
    m=sub.add_parser("remount")
    m.add_argument("inbox")
    m.add_argument("sequence")
    a=p.parse_args()
    if a.action=="snapshot":
        lines=snapshot_commands(a.image,a.inbox,a.sequence)
    elif a.action=="release":
        lines=release_commands(a.inbox,a.sequence,a.consumed_sequence)
    else:
        lines=remount_commands(a.inbox,a.sequence)
    print("#!/bin/sh\nset -eu\n# Disposable bench only. Review before running as root.\n"+"\n".join(lines))

if __name__=="__main__":
    main()
