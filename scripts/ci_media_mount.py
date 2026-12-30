"""Hosted private-mount-namespace proof; two synthetic tmpfs media only."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

from sim.media_mount import ExpectedMount, MARKER, MediaMountUnavailable, MountFence
from sim.media_service import MountProof


def require_disposable():
    if (os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true"
            or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted"
            or os.readlink("/proc/self/ns/mnt")==os.readlink("/proc/1/ns/mnt")):
        raise RuntimeError("Require disposable hosted private mount namespace")


def command(*args):
    subprocess.run(args,check=True,timeout=10,capture_output=True)


def expected(point,proof):
    dev=point.stat().st_dev
    return ExpectedMount(proof,f"{os.major(dev)}:{os.minor(dev)}","tmpfs")


def denied(call):
    try:
        call()
    except MediaMountUnavailable:
        return
    raise RuntimeError("unsafe synthetic mount access was accepted")


def opened(fence,name):
    with fence.open_file(name) as fd:
        return os.read(fd,8192)


def enter(point,expectation):
    with MountFence(point,expectation):
        pass


def tmpfs(point):
    command("mount","-t","tmpfs","-o","size=8M,nosuid,nodev,noexec","tmpfs",str(point))


def is_mountpoint(point):
    return subprocess.run(["mountpoint","-q",str(point)],timeout=5).returncode==0


def main():
    require_disposable()
    with tempfile.TemporaryDirectory(prefix="media-mount-ci-") as temp:
        work=Path(temp)
        point=work/"medium"
        point.mkdir()
        # Even a populated underlying directory is not the mounted medium.
        (point/"event.bin").write_bytes(b"underlying")
        a,b=(MountProof(secrets.token_hex(16),secrets.token_hex(16)) for _ in range(2))
        nested=point/"nested"
        first,second=b"A"*4096,b"B"*4096
        try:
            tmpfs(point)
            old=expected(point,a)
            (point/MARKER).write_bytes(old.marker())
            (point/"event.bin").write_bytes(first)
            (point/"source").mkdir()
            (point/"source"/"event.bin").write_bytes(first)
            nested.mkdir()
            denied(lambda:enter(point/"source",old))
            alias=work/"alias"
            alias.symlink_to(point)
            denied(lambda:enter(alias,old))
            (point/"link").symlink_to("event.bin")
            (point/"hard").hardlink_to(point/"event.bin")
            # Hardlink count and a symlink are both rejected.
            with MountFence(point,old) as fence:
                denied(lambda:opened(fence,"hard"))
                denied(lambda:opened(fence,"link"))
                (point/"hard").unlink()
                assert opened(fence,"event.bin")==first
                # Same filesystem device but a different mount ID.
                command("mount","--bind",str(point/"source"),str(nested))
                denied(lambda:opened(fence,"nested/event.bin"))
                command("umount",str(nested))
                denied(lambda:opened(fence,"../event.bin"))
                original=old.marker()
                (point/MARKER).write_bytes(b"wrong")
                denied(fence.check)
                (point/MARKER).write_bytes(original)
                fence.check()
                # Hold an actual file fd while replacing the exact path.
                # The old bytes remain pinned but the result must not be
                # accepted after the context's final identity check.
                def replace_during_read():
                    with fence.open_file("event.bin") as fd:
                        assert os.read(fd,8192)==first
                        command("umount","-l",str(point))
                        denied(fence.check)
                        assert (point/"event.bin").read_bytes()==b"underlying"
                        tmpfs(point)
                        (point/MARKER).write_bytes(original)  # cloned marker
                        (point/"event.bin").write_bytes(second)
                        os.lseek(fd,0,os.SEEK_SET)
                        assert os.read(fd,8192)==first
                    raise RuntimeError("stale read was accepted")
                denied(replace_during_read)
                denied(fence.check)
                denied(lambda:enter(point,old))
                new=expected(point,b)
                (point/MARKER).write_bytes(new.marker())
                with MountFence(point,new) as fresh:
                    assert opened(fresh,"event.bin")==second
            print("ISOLATED_MEDIA_MOUNT_PASS old_read_pinned=1 replaced_path_rejected=1 "
                  "same_device_nested_mount_rejected=1 non_mount_path_rejected=1 marker_mismatch_rejected=1 "
                  "symlink_hardlink_rejected=1 new_read_verified=1",flush=True)
        finally:
            if nested.exists() and is_mountpoint(nested):
                command("umount",str(nested))
            if is_mountpoint(point):
                command("umount",str(point))


if __name__=="__main__":
    main()
