import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from xiaomiauto_usb.micam import probe_duration
from xiaomiauto_usb.snapshot_mount import PinnedView, SnapshotMountUnavailable, mount_identity


@unittest.skipUnless(sys.platform=="linux","Linux descriptor path proof")
class TestPinnedSnapshot(unittest.TestCase):
    def test_descriptor_path_is_not_retargeted_by_directory_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            view=root/"view"
            view.mkdir()
            (view/"clip").write_bytes(b"old")
            fd=os.open(view,os.O_RDONLY|os.O_DIRECTORY)
            def identity(_view,_image,descriptor):
                info=os.fstat(descriptor)
                return str(info.st_dev),str(info.st_ino)
            try:
                pinned=PinnedView(view,root/"image",fd,identity(view,None,fd))
                with patch("xiaomiauto_usb.snapshot_mount.mount_identity",side_effect=identity):
                    pinned.check()
                    view.rename(root/"old")
                    view.mkdir()
                    (view/"clip").write_bytes(b"new")
                    self.assertEqual((Path(pinned)/"clip").read_bytes(),b"old")
                    self.assertEqual((view/"clip").read_bytes(),b"new")
                    with self.assertRaises(SnapshotMountUnavailable):
                        pinned.check()
                pinned.fd=None
                with self.assertRaises(SnapshotMountUnavailable):
                    Path(pinned)
            finally:
                os.close(fd)

    def test_mount_identity_rejects_nested_mount_ids_not_unrelated_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            view=root/"view"
            view.mkdir()
            image=root/"image"
            image.touch()
            fd=os.open(view,os.O_RDONLY|os.O_DIRECTORY)
            try:
                dev=os.fstat(fd).st_dev
                device=f"{os.major(dev)}:{os.minor(dev)}"
                fdinfo=root/"fdinfo"
                fdinfo.mkdir()
                (fdinfo/str(fd)).write_text("mnt_id: 20\n")
                sysfs=root/"sys"
                (sysfs/device/"loop").mkdir(parents=True)
                (sysfs/device/"loop/backing_file").write_text(str(image)+"\n")
                (sysfs/device/"ro").write_text("1\n")
                mountinfo=root/"mountinfo"
                selected=f"20 10 {device} / {view} ro - exfat loop0 ro\n"
                sibling=f"21 10 {device} / {root/'view-other'} ro - exfat loop1 ro\n"
                def check():
                    return mount_identity(view,image,fd,mountinfo=mountinfo,
                                          fdinfo=fdinfo,sysfs=sysfs)
                mountinfo.write_text(selected+sibling)
                self.assertEqual(check(),("20",device))
                for child in (device,"0:99"):
                    mountinfo.write_text(selected+sibling+
                        f"22 20 {child} / {view/'nested'} ro - exfat loop2 ro\n")
                    with self.assertRaises(SnapshotMountUnavailable):
                        check()
            finally:
                os.close(fd)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
    def test_probe_uses_open_file_descriptor_not_path_resolution(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"fixture.mp4"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","lavfi",
                            "-i","testsrc2=size=160x120:rate=10","-t","1","-c:v","mpeg4",str(path)],
                           check=True,capture_output=True,timeout=30)
            with patch.object(Path,"resolve",side_effect=AssertionError("path resolution forbidden")):
                self.assertAlmostEqual(probe_duration(path),1)


if __name__=="__main__":
    unittest.main()
