"""Create and format a NEW disposable exFAT image for bench tests only."""
import argparse
import os
from pathlib import Path
import subprocess


def prepare(path,size_mib,*,run=subprocess.run):
    path=Path(path)
    if path.name!="disposable.img" or path.is_symlink() or not path.parent.is_dir() or size_mib<128:
        raise ValueError("new disposable.img, at least 128 MiB, required")
    # Exclusive creation protects existing footage/images/volumes. Never accept
    # a raw device, symlink or existing file as the mkfs argument.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        os.ftruncate(fd,size_mib*1048576)
        os.fsync(fd)
    finally:
        os.close(fd)
    try:
        run(["mkfs.exfat","-n","XIAOMBENCH",str(path.resolve())],check=True)
    except BaseException:
        # Retain this newly created disposable image on formatting error so the
        # operator can inspect/recover without any implicit removal.
        raise
    return path


def main():
    p=argparse.ArgumentParser()
    p.add_argument("image",type=Path)
    p.add_argument("--size-mib",type=int,default=2048)
    a=p.parse_args()
    print(prepare(a.image,a.size_mib))

if __name__=="__main__":
    main()
