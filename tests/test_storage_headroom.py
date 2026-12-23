from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from bench.storage_headroom import estimate,MIB

class TestHeadroom(unittest.TestCase):
    def test_retained_logical_sizes_count_and_hold(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/"source";src.mkdir()
            image=src/"disposable.img"
            with image.open("wb") as f:f.truncate(128*MIB)
            inbox=root/"inbox";inbox.mkdir()
            for name in ("00000000000000000001",".publishing-00000000000000000002"):
                snap=inbox/name/"snapshot";snap.mkdir(parents=True)
                with (snap/"disposable.img").open("wb") as f:f.truncate(128*MIB)
            with patch("bench.storage_headroom.os.statvfs",return_value=SimpleNamespace(f_bavail=400,f_frsize=MIB)):
                r=estimate(image,inbox,64)
                self.assertEqual(r["required_bytes"],448*MIB)
                self.assertFalse(r["allowed"])
                self.assertEqual(r["retained_count"],2)
            with patch("bench.storage_headroom.os.statvfs",return_value=SimpleNamespace(f_bavail=449,f_frsize=MIB)):
                self.assertTrue(estimate(image,inbox,64)["allowed"])
            self.assertEqual(image.stat().st_size,128*MIB)
