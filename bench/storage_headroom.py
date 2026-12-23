"""Conservative COW headroom estimate; not a physical release guarantee."""
import argparse
import json
import os
from pathlib import Path
import re

from .storage_plan import image_path

MIB=1024*1024


def estimate(image,inbox,reserve_mib):
    image=image_path(image)
    inbox=Path(inbox)
    if (inbox.is_symlink() or not inbox.is_dir() or reserve_mib<64 or
        image.parent.is_relative_to(inbox.resolve()) or
        inbox.resolve().is_relative_to(image.parent)):
        raise ValueError("invalid disposable storage headroom")
    remaining=0
    count=0
    # Include unpublished/read-only retained copies. Deliberately overestimate
    # remaining COW exposure by the full logical size of every retained image.
    for child in inbox.iterdir():
        if not re.fullmatch(r"(?:\.publishing-)?[0-9]{20}",child.name):
            continue
        if child.is_symlink() or not child.is_dir():
            raise ValueError("unsafe retained snapshot")
        snap=child/"snapshot"
        if snap.is_symlink():
            raise ValueError("unsafe retained snapshot")
        if not snap.exists():
            continue
        retained=image_path(snap/"disposable.img")
        remaining+=retained.stat().st_size
        count+=1
    free=os.statvfs(inbox)
    available=free.f_bavail*free.f_frsize
    new=image.stat().st_size
    required=remaining+new+reserve_mib*MIB
    return {"allowed":available>required,"estimated_available_bytes":available,
            "retained_count":count,"retained_logical_bytes":remaining,
            "candidate_logical_bytes":new,"reserve_bytes":reserve_mib*MIB,
            "required_bytes":required,"evidence":"conservative statvfs estimate; not an allocation guarantee"}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("image",type=Path)
    p.add_argument("inbox",type=Path)
    p.add_argument("--reserve-mib",required=True,type=int)
    a=p.parse_args()
    result=estimate(a.image,a.inbox,a.reserve_mib)
    print(json.dumps(result))
    if not result["allowed"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()
