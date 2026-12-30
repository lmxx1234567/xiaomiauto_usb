"""Build a no-autostart Debian package for the software-only bench.

Architecture: all (Python source, no compiled executables). This does not
create or flash any boot image and does not touch the system package database.
"""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
NAME="xiaomiauto-usb"
DEFAULT_VERSION="0.1.0~bench11"


def copy_tree(source,target):
    # Explicit text/code fixture allowlist; never collect private runtime files,
    # captures, credentials, caches, disk images or arbitrary user files.
    suffixes={".py",".md",".json"}
    for path in sorted(source.rglob("*")):
        if path.is_symlink() or not path.is_file() or path.suffix not in suffixes:
            continue
        relative=path.relative_to(source)
        if any(part.startswith(".") or part=="__pycache__" for part in relative.parts):
            continue
        dest=target/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,dest)
        dest.chmod(0o644)


def build(output,version=DEFAULT_VERSION):
    if not re.fullmatch(r"[0-9][0-9A-Za-z.+~:-]*",version):
        raise ValueError("invalid Debian version")
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    artifact=output/f"{NAME}_{version}_all.deb"
    if artifact.exists():
        raise FileExistsError(artifact.name)
    with tempfile.TemporaryDirectory() as folder:
        staging=Path(folder)/"pkg"
        debian=staging/"DEBIAN"
        debian.mkdir(parents=True)
        (debian/"control").write_text(
            f"Package: {NAME}\nVersion: {version}\nArchitecture: all\n"
            "Maintainer: XiaomiAuto USB contributors\nSection: utils\nPriority: optional\n"
            "Depends: python3 (>= 3.11), ffmpeg, openssh-client\n"
            "Suggests: exfatprogs, btrfs-progs, fio, usbutils, openssh-server\n"
            "Description: Experimental XiaomiAuto USB backup bench software\n"
            " Synthetic-only software prototype; no vehicle compatibility claim.\n"
            " Installation does not enable services, edit boot configuration, or bind USB.\n"
        )
        lib=staging/"usr/lib"/NAME
        for name in ("xiaomiauto_usb","bench","sim","tests","contracts","scenarios","docs"):
            copy_tree(ROOT/name,lib/name)
        (lib/"scripts").mkdir()
        shutil.copyfile(ROOT/"scripts/sync_project.py",lib/"scripts/sync_project.py")
        shutil.copyfile(ROOT/"README.md",lib/"README.md")
        shutil.copyfile(ROOT/"LICENSE",lib/"LICENSE")
        bin_dir=staging/"usr/bin"
        bin_dir.mkdir(parents=True)
        wrapper=bin_dir/NAME
        shutil.copyfile(ROOT/"packaging"/NAME,wrapper)
        wrapper.chmod(0o755)
        units=staging/"usr/lib/systemd/system"
        units.mkdir(parents=True)
        docs=staging/"usr/share/doc"/NAME
        docs.mkdir(parents=True)
        shutil.copyfile(ROOT/"LICENSE",docs/"copyright")
        for p in (ROOT/"packaging").glob("*.service"):
            shutil.copyfile(p,units/p.name)
        for p in (ROOT/"packaging").glob("*.example"):
            shutil.copyfile(p,docs/p.name)
        env=os.environ.copy()
        env.setdefault("SOURCE_DATE_EPOCH","0")
        temp=Path(folder)/artifact.name
        subprocess.run(["dpkg-deb","--root-owner-group","--build",str(staging),str(temp)],
                       env=env,check=True)
        # Refuse replacement even on a concurrent builder.
        with artifact.open("xb") as out,temp.open("rb") as src:
            shutil.copyfileobj(src,out)
    return artifact


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True)
    p.add_argument("--version",default=DEFAULT_VERSION)
    a=p.parse_args()
    print(build(a.out,a.version))
