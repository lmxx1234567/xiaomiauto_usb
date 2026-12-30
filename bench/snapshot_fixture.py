"""Unprivileged, disposable-directory snapshot provider for software testing.

Not an adapter for a live USB recording volume. The caller provides a closed
fixture tree. Publication is atomic, with READY inside the final numbered view.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import tempfile

from xiaomiauto_usb.manifest import regular, sync_dir, sync_tree


def publish(source,inbox,sequence,reserve=0,*,copy=shutil.copytree):
    source,inbox=Path(source),Path(inbox)
    if not re.fullmatch(r"[0-9]{20}",sequence) or reserve<0:
        raise ValueError("invalid sequence or reserve")
    if (source.is_symlink() or inbox.is_symlink() or not source.is_dir() or not inbox.is_dir()
        or source.resolve().is_relative_to(inbox.resolve())
        or inbox.resolve().is_relative_to(source.resolve())):
        raise ValueError("disposable source and inbox must be separate directories")
    numbers=[p.name for p in inbox.iterdir() if re.fullmatch(r"[0-9]{20}",p.name)]
    if numbers and sequence <= max(numbers):
        raise ValueError("sequence must increase")
    if (inbox/sequence).exists():
        raise FileExistsError("snapshot already exists")
    total=0
    for p in source.rglob("*"):
        if p.is_symlink() or not (p.is_dir() or regular(p)):
            raise ValueError("unsafe fixture entry")
        if p.is_file():
            total+=p.stat().st_size
    if shutil.disk_usage(inbox).free < total+reserve:
        raise OSError("snapshot reserve")
    # A producer crash before rename leaves only a nonnumeric temp directory.
    # The consumer never treats it as a ready view.
    staging=Path(tempfile.mkdtemp(prefix=".publishing-",dir=inbox))
    try:
        view=staging/"view"
        copy(source,view,symlinks=True)
        for p in view.rglob("*"):
            if p.is_symlink() or not (p.is_dir() or regular(p)):
                raise ValueError("unsafe copied entry")
            if p.is_file():
                with p.open("rb") as f:
                    os.fsync(f.fileno())
        sync_tree(view)
        marker=staging/"FIXTURE"
        with marker.open("xb") as f:
            os.fsync(f.fileno())
        ready=staging/"READY"
        with ready.open("xb") as f:
            os.fsync(f.fileno())
        sync_dir(staging)
        # One producer is assumed; refuse an existing final path.
        target=inbox/sequence
        if target.exists():
            raise FileExistsError("snapshot already exists")
        staging.rename(target)
        sync_dir(inbox)
        return target
    except BaseException:
        # Only a newly created temporary fixture is cleaned up. The source and
        # any published snapshots are never removed by this function.
        if staging.exists(): shutil.rmtree(staging)
        raise


def main():
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path,help="closed disposable synthetic fixture")
    p.add_argument("inbox",type=Path)
    p.add_argument("sequence")
    p.add_argument("--reserve",type=int,default=0)
    a=p.parse_args()
    print(publish(a.source,a.inbox,a.sequence,a.reserve))

if __name__=="__main__":
    main()
