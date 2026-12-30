import os
from pathlib import Path
import tempfile
import unittest

from sim.media_mount import ExpectedMount, MediaMountUnavailable, MountFence, _parts
from sim.media_service import MountProof


class TestMediaMount(unittest.TestCase):
    def test_relative_path_only(self):
        self.assertEqual(_parts("MiCam/event/front.mp4"),["MiCam","event","front.mp4"])
        for name in ("","/absolute","../escape","a/../b","a//b","./a","nul\x00",
                     "newline\n","x"*256):
            with self.subTest():
                with self.assertRaises(MediaMountUnavailable):
                    _parts(name)

    def test_marker_exact_and_no_bearer_metadata(self):
        proof=MountProof("a"*32,"b"*32)
        mount=ExpectedMount(proof,"1:2","tmpfs")
        self.assertEqual(mount.marker(),b"v1 "+b"a"*32+b" "+b"b"*32+b"\n")

    @unittest.skipUnless(Path("/proc/self/mountinfo").is_file(),"Linux mount identity only")
    def test_regular_directory_cannot_be_used_as_mounted_medium(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory).resolve()
            proof=MountProof("a"*32,"b"*32)
            dev=path.stat().st_dev
            # Even if the marker and device match the parent filesystem, an
            # ordinary directory is not the exact separately mounted root.
            expectation=ExpectedMount(proof,f"{os.major(dev)}:{os.minor(dev)}","tmpfs")
            (path/".xiaomiauto-media").write_bytes(expectation.marker())
            with self.assertRaises(MediaMountUnavailable):
                with MountFence(path,expectation):
                    self.fail("ordinary directory accepted as media")


if __name__=="__main__":
    unittest.main()
